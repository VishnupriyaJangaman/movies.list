

import threading
import uuid
from pathlib import Path

import pandas as pd
from flask import Flask, jsonify, request, send_from_directory, abort
from flask_cors import CORS
print("OK")
from scraper import scrape_top_250, save_to_csv, ScraperError, DATA_DIR
from sample_data import generate_sample_csv, SAMPLE_MOVIES

app = Flask(__name__)
CORS(app)

# In-memory job tracker: job_id -> {"status": ..., "filename": ..., "error": ...}
JOBS = {}
JOBS_LOCK = threading.Lock()


def _run_scrape_job(job_id: str, headless: bool, limit: int | None):
    with JOBS_LOCK:
        JOBS[job_id]["status"] = "running"
    try:
        df = scrape_top_250(headless=headless, limit=limit)
        path = save_to_csv(df)
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "completed"
            JOBS[job_id]["filename"] = path.name
            JOBS[job_id]["row_count"] = len(df)
    except ScraperError as e:
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["error"] = str(e)
    except Exception as e:
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["error"] = f"Unexpected error: {e}"


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/api/scrape", methods=["POST"])
def trigger_scrape():
    """
    Trigger a scrape job. Body (JSON, all optional):
        {
            "mode": "live" | "sample",   default "sample"
            "headless": true | false,    default true
            "limit": <int>               default null (all 250)
        }

    Live mode requires Chrome + Chromedriver + internet access to imdb.com
    on the machine running this backend. Sample mode instantly returns a
    bundled demo dataset, useful for testing the full pipeline (including
    in sandboxed/CI environments without a browser).
    """
    body = request.get_json(silent=True) or {}
    mode = body.get("mode", "sample")
    headless = body.get("headless", True)
    limit = body.get("limit")

    if mode == "sample":
        path = generate_sample_csv()
        df = pd.read_csv(path)
        if limit:
            df = df.head(int(limit))
            df.to_csv(path, index=False)
        return jsonify(
            {
                "status": "completed",
                "mode": "sample",
                "filename": path.name,
                "row_count": len(df),
            }
        )

    # Live mode: run scrape asynchronously since it can take 20-60+ seconds
    job_id = str(uuid.uuid4())
    with JOBS_LOCK:
        JOBS[job_id] = {"status": "queued", "mode": "live", "filename": None, "error": None}

    thread = threading.Thread(target=_run_scrape_job, args=(job_id, headless, limit), daemon=True)
    thread.start()

    return jsonify({"status": "queued", "job_id": job_id, "mode": "live"}), 202


@app.route("/api/scrape/status/<job_id>", methods=["GET"])
def scrape_status(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job:
        abort(404, description="Job not found")
    return jsonify(job)


@app.route("/api/runs", methods=["GET"])
def list_runs():
    """List all CSV files in the data directory with basic metadata."""
    files = sorted(DATA_DIR.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    runs = []
    for f in files:
        try:
            df = pd.read_csv(f)
            runs.append(
                {
                    "filename": f.name,
                    "row_count": len(df),
                    "modified": f.stat().st_mtime,
                    "is_sample": f.name == "sample_top250.csv",
                }
            )
        except Exception:
            continue
    return jsonify(runs)


@app.route("/api/runs/<filename>", methods=["GET"])
def get_run(filename):
    """Return a run's data as JSON, with optional sort/filter query params."""
    path = DATA_DIR / filename
    if not path.exists() or path.suffix != ".csv":
        abort(404, description="Run not found")

    df = pd.read_csv(path)

    search = request.args.get("search", "").strip().lower()
    if search:
        df = df[df["title"].str.lower().str.contains(search, na=False)]

    sort_by = request.args.get("sort_by")
    if sort_by in df.columns:
        ascending = request.args.get("order", "asc") == "asc"
        df = df.sort_values(by=sort_by, ascending=ascending)

    return jsonify(
        {
            "filename": filename,
            "row_count": len(df),
            "data": df.to_dict(orient="records"),
        }
    )


@app.route("/api/download/<filename>", methods=["GET"])
def download_run(filename):
    path = DATA_DIR / filename
    if not path.exists() or path.suffix != ".csv":
        abort(404, description="File not found")
    return send_from_directory(DATA_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
