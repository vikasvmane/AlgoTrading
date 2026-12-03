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
from backend.providers.base import ProviderAdapter, ProviderAuthenticationError, ProviderClient, ProviderError
from backend.providers.registry import available_providers, get_provider
from backend.signals import scan_nifty100


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SESSION_FILE = PROJECT_ROOT / "backend" / ".local" / "broker_session.json"
LEGACY_SESSION_FILE = PROJECT_ROOT / "backend" / ".local" / "kite_session.json"
ACTIVE_PROVIDER_ID = os.getenv("TRADING_DATA_PROVIDER", "zerodha").strip().lower()

app = FastAPI(title="Local Trading Dashboard API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


class LoginRequest(BaseModel):
    credentials: dict[str, str] | None = None
    # Legacy Kite fields remain accepted while clients move to provider + credentials.
    api_key: str | None = Field(default=None, max_length=256)
    api_secret: str | None = Field(default=None, max_length=256)
    request_token: str | None = Field(default=None, max_length=512)


class SignalScanRequest(BaseModel):
    short_period: int = Field(default=6, ge=2, le=100)
    long_period: int = Field(default=30, ge=3, le=250)
    lookback_days: int = Field(default=90, ge=1, le=365)
    max_stocks: int = Field(default=25, ge=1, le=100)


class MySignalScanRequest(SignalScanRequest):
    max_stocks: int = Field(default=100, ge=1, le=100)


SIGNAL_JOBS: dict[str, dict[str, Any]] = {}
SIGNAL_JOBS_LOCK = threading.Lock()


def read_session() -> dict[str, Any] | None:
    for session_path in (SESSION_FILE, LEGACY_SESSION_FILE):
        try:
            data: Any = json.loads(session_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                continue
            provider_id = data.get("provider_id")
            session_data = data.get("session_data")
            if provider_id and isinstance(session_data, dict) and session_data:
                if str(provider_id).strip().lower() != ACTIVE_PROVIDER_ID:
                    continue
                return {"provider_id": str(provider_id), "session_data": session_data}
            # Read existing local Kite sessions without forcing the user to log in again.
            if data.get("api_key") and data.get("access_token"):
                if ACTIVE_PROVIDER_ID != "zerodha":
                    continue
                return {
                    "provider_id": "zerodha",
                    "session_data": {"api_key": str(data["api_key"]), "access_token": str(data["access_token"])},
                }
        except (OSError, ValueError, TypeError):
            continue
    return None


def save_session(provider_id: str, session_data: dict[str, str]) -> None:
    session_dir = SESSION_FILE.parent
    session_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(session_dir, 0o700)
    except OSError:
        pass

    fd, temp_name = tempfile.mkstemp(prefix="provider-session-", dir=session_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as temp_file:
            json.dump({"provider_id": provider_id, "session_data": session_data}, temp_file)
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


def authenticated_connection() -> tuple[ProviderAdapter, ProviderClient]:
    session = read_session()
    if not session:
        raise HTTPException(status_code=401, detail="Log in to a supported provider to continue.")
    provider = get_provider(session["provider_id"])
    if provider is None:
        raise HTTPException(status_code=401, detail="The saved provider is unavailable. Log in again with a supported provider.")
    try:
        client = provider.connect(session["session_data"])
    except ProviderAuthenticationError:
        raise HTTPException(status_code=401, detail=f"The saved {provider.display_name} session has expired. Log in again to continue.") from None
    return provider, client


def configured_provider() -> ProviderAdapter:
    provider = get_provider(ACTIVE_PROVIDER_ID)
    if provider is None:
        raise HTTPException(
            status_code=500,
            detail=f"TRADING_DATA_PROVIDER is set to an unsupported provider: {ACTIVE_PROVIDER_ID}.",
        )
    return provider


@app.middleware("http")
async def no_store(response_request, call_next):
    response: Response = await call_next(response_request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return response


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/providers")
def providers() -> list[dict[str, str]]:
    return available_providers()


@app.get("/api/providers/active")
def active_provider() -> dict[str, str]:
    provider = configured_provider()
    return {
        "id": provider.provider_id,
        "name": provider.display_name,
        "authorization_code_label": provider.authorization_code_label,
    }


@app.get("/api/auth/authorize-url")
def authorize_url(api_key: str) -> dict[str, str]:
    provider = configured_provider()
    try:
        return {"url": provider.authorization_url(api_key)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@app.get("/api/auth/status")
def auth_status() -> dict[str, bool]:
    return {"authenticated": read_session() is not None}


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict[str, bool]:
    provider = configured_provider()
    credentials = payload.credentials
    if credentials is None:
        credentials = {
            key: value for key, value in {
                "api_key": payload.api_key,
                "api_secret": payload.api_secret,
                "request_token": payload.request_token,
            }.items() if value is not None
        }
    try:
        session_data = provider.authenticate(credentials)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except ProviderAuthenticationError:
        raise HTTPException(
            status_code=401,
            detail=f"{provider.display_name} could not validate these login details. Check them and try again.",
        ) from None
    except ProviderError:
        raise HTTPException(status_code=502, detail=f"Could not reach {provider.display_name} to complete login.") from None

    try:
        save_session(provider.provider_id, session_data)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Login succeeded, but the local provider session could not be saved.",
        ) from None

    # Provider access tokens are deliberately never included in the response.
    return {"authenticated": True}


@app.delete("/api/auth/session", status_code=204)
def logout() -> Response:
    try:
        SESSION_FILE.unlink(missing_ok=True)
        LEGACY_SESSION_FILE.unlink(missing_ok=True)
    except OSError:
        raise HTTPException(status_code=500, detail="Could not clear the saved provider session.") from None
    return Response(status_code=204)


@app.get("/api/profile")
def profile() -> dict[str, Any]:
    provider, client = authenticated_connection()
    try:
        return {**client.profile(), "provider_name": provider.display_name}
    except ProviderAuthenticationError:
        raise HTTPException(
            status_code=401,
            detail=f"The saved {provider.display_name} session has expired. Log in again to continue.",
        ) from None
    except ProviderError:
        raise HTTPException(status_code=502, detail=f"Could not fetch the {provider.display_name} profile.") from None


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
        provider, client = authenticated_connection()
        with SIGNAL_JOBS_LOCK:
            if job_id in SIGNAL_JOBS:
                SIGNAL_JOBS[job_id]["message"] = f"Loading {provider.display_name} holdings…" if portfolio_mode else f"Loading the official Nifty 100 list and {provider.display_name} instruments…"

        result = scan_nifty100(
            provider=client,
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
            message = "Could not complete the portfolio scan. Check the provider connection and session." if portfolio_mode else "Could not complete the Nifty 100 scan. Check the provider connection and session."
        with SIGNAL_JOBS_LOCK:
            SIGNAL_JOBS[job_id].update({"status": "error", "message": message})


def _start_signal_scan(payload: SignalScanRequest, background_tasks: BackgroundTasks, portfolio_mode: bool) -> dict[str, str]:
    if payload.short_period >= payload.long_period:
        raise HTTPException(status_code=422, detail="Short SMA must be smaller than Long SMA.")
    authenticated_connection()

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
