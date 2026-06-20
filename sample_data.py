 

import pandas as pd
from pathlib import Path
from datetime import datetime

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# A representative slice of well-known, consistently top-ranked films.
# Ranks/ratings are illustrative for demo purposes and will differ from
# IMDb's live, constantly-fluctuating values.
SAMPLE_MOVIES = [
    (1, "The Shawshank Redemption", 1994, 9.3),
    (2, "The Godfather", 1972, 9.2),
    (3, "The Dark Knight", 2008, 9.0),
    (4, "The Godfather Part II", 1974, 9.0),
    (5, "12 Angry Men", 1957, 9.0),
    (6, "Schindler's List", 1993, 9.0),
    (7, "The Lord of the Rings: The Return of the King", 2003, 9.0),
    (8, "Pulp Fiction", 1994, 8.9),
    (9, "The Lord of the Rings: The Fellowship of the Ring", 2001, 8.9),
    (10, "The Good, the Bad and the Ugly", 1966, 8.8),
    (11, "Forrest Gump", 1994, 8.8),
    (12, "The Lord of the Rings: The Two Towers", 2002, 8.8),
    (13, "Fight Club", 1999, 8.8),
    (14, "Inception", 2010, 8.8),
    (15, "Star Wars: Episode V - The Empire Strikes Back", 1980, 8.7),
    (16, "The Matrix", 1999, 8.7),
    (17, "Goodfellas", 1990, 8.7),
    (18, "One Flew Over the Cuckoo's Nest", 1975, 8.7),
    (19, "Interstellar", 2014, 8.7),
    (20, "Se7en", 1995, 8.6),
    (21, "It's a Wonderful Life", 1946, 8.6),
    (22, "Seven Samurai", 1954, 8.6),
    (23, "The Silence of the Lambs", 1991, 8.6),
    (24, "Saving Private Ryan", 1998, 8.6),
    (25, "City of God", 2002, 8.6),
    (26, "Life Is Beautiful", 1997, 8.6),
    (27, "The Green Mile", 1999, 8.6),
    (28, "Star Wars", 1977, 8.6),
    (29, "Terminator 2: Judgment Day", 1991, 8.6),
    (30, "Back to the Future", 1985, 8.5),
]


def generate_sample_csv() -> Path:
    df = pd.DataFrame(SAMPLE_MOVIES, columns=["rank", "title", "year", "rating"])
    path = DATA_DIR / "sample_top250.csv"
    df.to_csv(path, index=False)
    print(f"Sample CSV written to {path} ({len(df)} rows)")
    return path


if __name__ == "__main__":
    generate_sample_csv()
