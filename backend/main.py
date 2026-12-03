from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from kiteconnect import KiteConnect
from backend.signals import scan_nifty100


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SESSION_FILE = PROJECT_ROOT / "backend" / ".local" / "kite_session.json"

app = FastAPI(title="Kite Connect Local API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


class LoginRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=256)
    api_secret: str = Field(min_length=1, max_length=256)
    request_token: str = Field(min_length=1, max_length=512)


class SignalScanRequest(BaseModel):
    short_period: int = Field(default=6, ge=2, le=100)
    long_period: int = Field(default=30, ge=3, le=250)
    lookback_days: int = Field(default=90, ge=1, le=365)
    max_stocks: int = Field(default=25, ge=1, le=100)


class MySignalScanRequest(SignalScanRequest):
    max_stocks: int = Field(default=100, ge=1, le=100)


SIGNAL_JOBS: dict[str, dict[str, Any]] = {}
SIGNAL_JOBS_LOCK = threading.Lock()


def read_session() -> dict[str, str] | None:
    try:
        data: Any = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("api_key") and data.get("access_token"):
            return {"api_key": str(data["api_key"]), "access_token": str(data["access_token"])}
    except (OSError, ValueError, TypeError):
        return None
    return None


def save_session(api_key: str, access_token: str) -> None:
    session_dir = SESSION_FILE.parent
    session_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(session_dir, 0o700)
    except OSError:
        pass

    fd, temp_name = tempfile.mkstemp(prefix="kite-session-", dir=session_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as temp_file:
            json.dump({"api_key": api_key, "access_token": access_token}, temp_file)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        try:
            os.chmod(temp_name, 0o600)
        except OSError:
            pass
        os.replace(temp_name, SESSION_FILE)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def authenticated_client() -> KiteConnect:
    session = read_session()
    if not session:
        raise HTTPException(status_code=401, detail="Log in to Kite Connect to continue.")
    kite = KiteConnect(api_key=session["api_key"])
    kite.set_access_token(session["access_token"])
    return kite


@app.middleware("http")
async def no_store(response_request, call_next):
    response: Response = await call_next(response_request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return response


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/auth/status")
def auth_status() -> dict[str, bool]:
    return {"authenticated": read_session() is not None}


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict[str, bool]:
    kite = KiteConnect(api_key=payload.api_key.strip())
    try:
        session = kite.generate_session(
            payload.request_token.strip(),
            api_secret=payload.api_secret.strip(),
        )
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Kite could not validate this request token. Check the values and try again.",
        ) from None

    try:
        save_session(payload.api_key.strip(), session["access_token"])
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Login succeeded, but the local session could not be saved.",
        ) from None

    # The access token is deliberately never included in the response.
    return {"authenticated": True}


@app.delete("/api/auth/session", status_code=204)
def logout() -> Response:
    try:
        SESSION_FILE.unlink(missing_ok=True)
    except OSError:
        raise HTTPException(status_code=500, detail="Could not clear the local Kite session.") from None
    return Response(status_code=204)


@app.get("/api/profile")
def profile() -> dict[str, Any]:
    kite = authenticated_client()
    try:
        data = kite.profile()
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="The saved Kite session has expired. Log in again to continue.",
        ) from None

    return {
        "user_name": data.get("user_name", ""),
        "user_id": data.get("user_id", ""),
        "products": data.get("products", []),
        "exchanges": data.get("exchanges", []),
    }


def run_signal_scan(job_id: str, payload: SignalScanRequest, portfolio_mode: bool = False) -> None:
    def update_progress(processed: int, total: int, symbol: str) -> None:
        with SIGNAL_JOBS_LOCK:
            job = SIGNAL_JOBS.get(job_id)
            if job is None:
                return
            job.update({
                "status": "running",
                "processed": processed,
                "total": total,
                "progress": round(processed * 100 / total) if total else 0,
                "message": f"Checking {symbol} · {processed} of {total}",
            })

    try:
        with SIGNAL_JOBS_LOCK:
            SIGNAL_JOBS[job_id]["status"] = "running"
            SIGNAL_JOBS[job_id]["message"] = "Loading your Kite NSE holdings…" if portfolio_mode else "Loading the official Nifty 100 list and Kite instruments…"

        result = scan_nifty100(
            kite=authenticated_client(),
            short_period=payload.short_period,
            long_period=payload.long_period,
            lookback_days=payload.lookback_days,
            max_stocks=payload.max_stocks,
            on_progress=update_progress,
            portfolio_mode=portfolio_mode,
        )
        with SIGNAL_JOBS_LOCK:
            SIGNAL_JOBS[job_id].update({
                "status": "complete",
                "progress": 100,
                "processed": result["matched"],
                "total": result["matched"],
                "message": "Scan complete",
                "summary": {
                    key: value for key, value in result.items()
                    if key not in {"results", "top_bullish", "top_bearish"}
                },
                "highlights": {
                    "bullish": result["top_bullish"],
                    "bearish": result["top_bearish"],
                },
                "results": result["results"],
            })
    except HTTPException as exc:
        message = exc.detail if exc.status_code == 401 else "Could not complete the stock scan."
        with SIGNAL_JOBS_LOCK:
            SIGNAL_JOBS[job_id].update({"status": "error", "message": message})
    except Exception as exc:
        if isinstance(exc, RuntimeError):
            message = str(exc)
        else:
            message = "Could not complete the portfolio scan. Check your network connection and Kite session." if portfolio_mode else "Could not complete the Nifty 100 scan. Check your network connection and Kite session."
        with SIGNAL_JOBS_LOCK:
            SIGNAL_JOBS[job_id].update({"status": "error", "message": message})


def _start_signal_scan(payload: SignalScanRequest, background_tasks: BackgroundTasks, portfolio_mode: bool) -> dict[str, str]:
    if payload.short_period >= payload.long_period:
        raise HTTPException(status_code=422, detail="Short SMA must be smaller than Long SMA.")
    authenticated_client()

    with SIGNAL_JOBS_LOCK:
        if any(job.get("status") in {"queued", "running"} for job in SIGNAL_JOBS.values()):
            raise HTTPException(status_code=409, detail="A signal scan is already running. Please wait for it to finish.")
        job_id = uuid4().hex
        SIGNAL_JOBS[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "processed": 0,
            "total": 0,
            "progress": 0,
            "message": "Preparing your scan…",
            "scan_type": "my_stocks" if portfolio_mode else "nifty100",
        }
        if len(SIGNAL_JOBS) > 12:
            completed = [key for key, job in SIGNAL_JOBS.items() if job.get("status") in {"complete", "error"}]
            for key in completed[:-8]:
                SIGNAL_JOBS.pop(key, None)

    background_tasks.add_task(run_signal_scan, job_id, payload, portfolio_mode)
    return {"job_id": job_id}


@app.post("/api/signals/scans", status_code=202)
def start_signal_scan(payload: SignalScanRequest, background_tasks: BackgroundTasks) -> dict[str, str]:
    return _start_signal_scan(payload, background_tasks, portfolio_mode=False)


@app.post("/api/signals/my-stocks/scans", status_code=202)
def start_my_stock_signal_scan(payload: MySignalScanRequest, background_tasks: BackgroundTasks) -> dict[str, str]:
    return _start_signal_scan(payload, background_tasks, portfolio_mode=True)

@app.get("/api/signals/scans/{job_id}")
def signal_scan_status(job_id: str) -> dict[str, Any]:
    with SIGNAL_JOBS_LOCK:
        job = SIGNAL_JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Scan not found. Generate signals to start a new scan.")
        return dict(job)
