"""Website Audit backend for Render (free web service).

Runs audit.py as a subprocess job. One job at a time (free instance).
The PageSpeed API key is accepted per-request, passed to the subprocess,
and never logged or stored.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

BASE = Path(__file__).parent
AUDIT_PY = BASE / "audit.py"
JOBS_DIR = Path(os.environ.get("JOBS_DIR", "/tmp/audit-jobs"))
JOBS_DIR.mkdir(parents=True, exist_ok=True)
MAX_LOG_LINES = 400
JOB_TTL_SECONDS = 6 * 3600  # finished job folders cleaned after this

app = FastAPI(title="Website Audit API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Vercel frontend calls from another domain
    allow_methods=["*"],
    allow_headers=["*"],
)

_lock = threading.Lock()
_jobs = {}  # job_id -> dict(status, log[list], summary, report_dir, started, finished)


class AuditRequest(BaseModel):
    site: str
    competitor: str | None = None
    limit: int = Field(default=0, ge=0)  # 0 = unlimited, sob page
    pagespeed: bool = False
    psi_key: str | None = None  # never logged/stored
    theme_ignore: bool = True
    history_snapshot: dict | None = None
    ignore_rules: str | None = None


def clean_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise HTTPException(400, "Website link dao")
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(400, "Shudhu http/https website link cholbe")
    return url


def cleanup_old_jobs():
    now = time.time()
    for job_id, job in list(_jobs.items()):
        if job["status"] in ("done", "error") and now - job["finished"] > JOB_TTL_SECONDS:
            shutil.rmtree(JOBS_DIR / job_id, ignore_errors=True)
            _jobs.pop(job_id, None)


def run_job(job_id: str, req: AuditRequest, site: str, competitor: str | None):
    job = _jobs[job_id]
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        cmd = [sys.executable, "-u", str(AUDIT_PY), "--site", site]
        if competitor:
            cmd += ["--compare", competitor]
        if req.limit:
            cmd += ["--limit", str(req.limit)]
        if req.pagespeed:
            cmd.append("--pagespeed")
            if req.psi_key and req.psi_key.strip():
                cmd += ["--psi-key", req.psi_key.strip()]

        ignore_lines = []
        if req.theme_ignore:
            ignore_lines.append(
                "all-pages: heading hierarchy* | Ghost theme byline H4, asol error na"
            )
        if req.ignore_rules and req.ignore_rules.strip():
            ignore_lines.append(req.ignore_rules.strip())
        if ignore_lines:
            ignore_file = job_dir / "ignore.txt"
            ignore_file.write_text("\n".join(ignore_lines) + "\n", encoding="utf-8")
            cmd += ["--ignore", str(ignore_file)]

        if req.history_snapshot:
            history_file = job_dir / "history_snapshot_prev.json"
            history_file.write_text(json.dumps(req.history_snapshot), encoding="utf-8")
            cmd += ["--history", str(history_file)]

        job["status"] = "running"
        proc = subprocess.Popen(
            cmd, cwd=job_dir, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True,
        )
        for line in proc.stdout:
            # safety: never let the psi key reach the log
            if req.psi_key and req.psi_key.strip() and req.psi_key.strip() in line:
                line = line.replace(req.psi_key.strip(), "***")
            job["log"].append(line.rstrip())
            del job["log"][:-MAX_LOG_LINES]
        proc.wait()

        # audit.py writes reports/ next to itself, not cwd — check both,
        # then move the fresh report into this job's folder.
        candidates = []
        for root in (job_dir / "reports", BASE / "reports"):
            if root.exists():
                candidates += [p for p in root.glob("*")
                               if p.is_dir() and p.name != "history"
                               and p.stat().st_mtime >= job["started"] - 5]
        if proc.returncode != 0 or not candidates:
            job["status"] = "error"
            job["error"] = "Audit shesh hoyni, log dekho"
            return
        found = max(candidates, key=lambda p: p.stat().st_mtime)
        report_dir = job_dir / "report"
        if found.resolve() != report_dir.resolve():
            shutil.move(str(found), str(report_dir))
        job["report_dir"] = str(report_dir)
        summary_file = report_dir / "summary.txt"
        job["summary"] = summary_file.read_text(encoding="utf-8") if summary_file.exists() else ""
        m = re.search(r"HEALTH SCORE:\s*(\d+)", job["summary"])
        job["health_score"] = int(m.group(1)) if m else None
        job["status"] = "done"
    except Exception as exc:  # noqa: BLE001
        job["status"] = "error"
        job["error"] = str(exc)
    finally:
        job["finished"] = time.time()
        _lock.release()


@app.get("/")
def health():
    return {"ok": True, "service": "website-audit", "busy": _lock.locked()}


@app.post("/audit")
def start_audit(req: AuditRequest):
    site = clean_url(req.site)
    competitor = clean_url(req.competitor) if req.competitor else None
    cleanup_old_jobs()
    if not _lock.acquire(blocking=False):
        return JSONResponse(
            status_code=429,
            content={"error": "busy",
                     "message": "Ekta audit already cholche, ektu pore abar try koro"},
        )
    job_id = uuid.uuid4().hex[:12]
    _jobs[job_id] = {"status": "queued", "log": [], "summary": "",
                     "health_score": None, "report_dir": None,
                     "started": time.time(), "finished": 0, "error": None}
    threading.Thread(target=run_job, args=(job_id, req, site, competitor),
                     daemon=True).start()
    return {"job_id": job_id, "status": "queued"}


def get_job(job_id: str) -> dict:
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job pawa jayni (server restart hole job muche jay)")
    return job


@app.get("/audit/{job_id}")
def job_status(job_id: str):
    job = get_job(job_id)
    return {
        "job_id": job_id,
        "status": job["status"],
        "log_tail": job["log"][-80:],
        "summary": job["summary"] if job["status"] == "done" else "",
        "health_score": job["health_score"],
        "error": job["error"],
    }


def report_file(job_id: str, name: str) -> Path:
    job = get_job(job_id)
    if job["status"] != "done" or not job["report_dir"]:
        raise HTTPException(409, "Report ekhono ready na")
    path = Path(job["report_dir"]) / name
    if not path.exists():
        raise HTTPException(404, f"{name} nai ei report-e")
    return path


@app.get("/audit/{job_id}/report.html")
def report_html(job_id: str):
    return FileResponse(report_file(job_id, "report.html"), media_type="text/html")


@app.get("/audit/{job_id}/history_snapshot.json")
def history_snapshot(job_id: str):
    return FileResponse(report_file(job_id, "history_snapshot.json"),
                        media_type="application/json",
                        filename="history_snapshot.json")


@app.get("/audit/{job_id}/report.zip")
def report_zip(job_id: str):
    job = get_job(job_id)
    if job["status"] != "done" or not job["report_dir"]:
        raise HTTPException(409, "Report ekhono ready na")
    report_dir = Path(job["report_dir"])
    zip_path = JOBS_DIR / job_id / "audit-report.zip"
    if not zip_path.exists():
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(report_dir.iterdir()):
                if f.is_file():
                    zf.write(f, arcname=f.name)
    return FileResponse(zip_path, media_type="application/zip",
                        filename="audit-report.zip")
