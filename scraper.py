"""
IMDb Top 250 Movie Rating Scraper
----------------------------------
Uses Selenium + Chrome WebDriver to scrape the IMDb Top 250 Movies list,
extracting rank, title, year, and rating. Saves results to CSV via pandas.

NOTE ON SELECTORS:
IMDb frequently changes its DOM/class names and serves different markup to
automated browsers. This scraper tries several selector strategies (CSS
selectors first, then a regex fallback over the raw page text) so it keeps
working across IMDb layout changes. If IMDb blocks the request entirely
(captcha / bot detection), the scraper raises a clear, descriptive error
instead of failing silently.
"""

import time
import re
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
from webdriver_manager.chrome import ChromeDriverManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("imdb_scraper")

IMDB_TOP250_URL = "https://www.imdb.com/chart/top/"
DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)


class ScraperError(Exception):
    """Raised when the scraper cannot extract data from IMDb."""
    pass


def _build_driver(headless: bool = True):
    """Configure and return a Chrome WebDriver instance."""
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    # A realistic user-agent reduces (but does not guarantee against) bot blocking.
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    options.add_argument("--lang=en-US")

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(30)
    return driver


def _parse_with_css(driver) -> list[dict]:
    """
    Primary strategy: locate list items via the chart's row containers.
    IMDb's current Top 250 page renders each movie as a list item with a
    title link (containing rank + name) and a metadata row (year, runtime,
    rating) plus a separate rating element.
    """
    wait = WebDriverWait(driver, 20)
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "li.ipc-metadata-list-summary-item")))

    rows = driver.find_elements(By.CSS_SELECTOR, "li.ipc-metadata-list-summary-item")
    results = []

    for row in rows:
        try:
            title_el = row.find_element(By.CSS_SELECTOR, "h3.ipc-title__text")
            raw_title = title_el.text.strip()  # e.g. "1. The Shawshank Redemption"

            rank_match = re.match(r"^(\d+)\.\s*(.+)$", raw_title)
            if rank_match:
                rank = int(rank_match.group(1))
                title = rank_match.group(2).strip()
            else:
                rank = None
                title = raw_title

            # Metadata (year, runtime, certificate) sits in small spans near the title
            year = None
            try:
                meta_items = row.find_elements(
                    By.CSS_SELECTOR, "span.cli-title-metadata-item"
                )
                if meta_items:
                    year_text = meta_items[0].text.strip()
                    year_match = re.search(r"(19|20)\d{2}", year_text)
                    if year_match:
                        year = int(year_match.group(0))
            except Exception:
                pass

            # Rating
            rating = None
            try:
                rating_el = row.find_element(
                    By.CSS_SELECTOR, "span.ipc-rating-star--rating"
                )
                rating = float(rating_el.text.strip())
            except Exception:
                pass

            if title:
                results.append(
                    {"rank": rank, "title": title, "year": year, "rating": rating}
                )
        except Exception as e:
            logger.warning(f"Skipping a row due to parse error: {e}")
            continue

    return results


def _parse_with_regex_fallback(driver) -> list[dict]:
    """
    Fallback strategy: scan the rendered page text for lines matching
    'N. Title (Year)' patterns near a decimal rating. Less precise, but
    survives most class-name churn since it doesn't depend on CSS classes.
    """
    page_text = driver.find_element(By.TAG_NAME, "body").text
    lines = page_text.split("\n")

    results = []
    pattern = re.compile(r"^(\d{1,3})\.\s+(.+)$")

    for i, line in enumerate(lines):
        m = pattern.match(line.strip())
        if not m:
            continue
        rank = int(m.group(1))
        title = m.group(2).strip()

        # Look at the next few lines for year and rating
        year = None
        rating = None
        for lookahead in lines[i + 1 : i + 4]:
            if year is None:
                ym = re.search(r"\b(19|20)\d{2}\b", lookahead)
                if ym:
                    year = int(ym.group(0))
            if rating is None:
                rm = re.match(r"^(\d\.\d)$", lookahead.strip())
                if rm:
                    rating = float(rm.group(1))
        if 1 <= rank <= 250:
            results.append({"rank": rank, "title": title, "year": year, "rating": rating})

    return results


def scrape_top_250(headless: bool = True, limit: int | None = None) -> pd.DataFrame:
    """
    Scrape IMDb's Top 250 Movies list.

    Args:
        headless: run Chrome without a visible window.
        limit: optionally restrict to the first N movies.

    Returns:
        pandas.DataFrame with columns: rank, title, year, rating

    Raises:
        ScraperError if no data could be extracted.
    """
    driver = None
    try:
        logger.info("Launching Chrome WebDriver...")
        driver = _build_driver(headless=headless)

        logger.info(f"Loading {IMDB_TOP250_URL} ...")
        driver.get(IMDB_TOP250_URL)

        # Allow dynamic content to render; scroll to trigger lazy-loaded rows.
        time.sleep(2)
        last_height = driver.execute_script("return document.body.scrollHeight")
        for _ in range(6):
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1)
            new_height = driver.execute_script("return document.body.scrollHeight")
            if new_height == last_height:
                break
            last_height = new_height

        try:
            results = _parse_with_css(driver)
        except TimeoutException:
            results = []

        if len(results) < 50:  # primary strategy likely failed or got blocked
            logger.warning("Primary selector strategy yielded too few results, trying fallback parser...")
            fallback = _parse_with_regex_fallback(driver)
            if len(fallback) > len(results):
                results = fallback

        if not results:
            raise ScraperError(
                "No movie data could be extracted. IMDb may have changed its page "
                "structure or blocked this request (bot detection / captcha)."
            )

        results.sort(key=lambda r: (r["rank"] is None, r["rank"]))
        if limit:
            results = results[:limit]

        df = pd.DataFrame(results, columns=["rank", "title", "year", "rating"])
        logger.info(f"Scraped {len(df)} movies successfully.")
        return df

    except WebDriverException as e:
        raise ScraperError(f"WebDriver/browser error: {e}") from e
    finally:
        if driver:
            driver.quit()


def save_to_csv(df: pd.DataFrame, filename: str | None = None) -> Path:
    """Save a DataFrame to CSV inside the data/ directory and return the path."""
    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"imdb_top250_{timestamp}.csv"
    path = DATA_DIR / filename
    df.to_csv(path, index=False)
    logger.info(f"Saved CSV to {path}")
    return path


if __name__ == "__main__":
    # Simple CLI usage: python scraper.py
    df = scrape_top_250(headless=True)
    save_to_csv(df)
    print(df.head(10).to_string(index=False))
