"""
Hustler FastAPI Sidecar — K-005
- Dinamik port (port=0, OS atar)
- Session token: Rust üretir, HUSTLER_SESSION_TOKEN ortam değişkeniyle iletir
  (stdout/argv/log'a ASLA yazılmaz); yoksa rastgele üretilir ve kimse bağlanamaz
- Port: HUSTLER_PORT (yoksa OS atar); Rust /health ile hazır olmayı yoklar
- /health endpoint
- RFC 9457 Problem Details hata formatı
- SSE endpoint
- Bearer token doğrulama middleware
"""

import asyncio
import os
import secrets
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
import uvicorn
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from services.core.hustler.api.auth import verify_token
from services.core.hustler.db import Database
from services.core.hustler.api.routes.discovery import router as discovery_router
from services.core.hustler.api.routes.jobs import router as jobs_router
from services.core.hustler.api.routes.pipeline import (
    router as pipeline_router,
    alias_router as pipeline_alias_router,
)
from services.core.hustler.api.routes.diagnostics import router as diagnostics_router
from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.storage.cache import YouTubeCache
from services.core.hustler.storage.channel_automations import ChannelAutomationRepository
from services.core.hustler.storage.channels import ChannelRepository
from services.core.hustler.storage.jobs import JobRepository
from services.core.hustler.storage.scripts import ScriptRepository
from services.core.hustler.storage.sessions import ProjectSessionRepository
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.infrastructure.llm_port import LLMPort

log = structlog.get_logger()


def resolve_data_dir() -> Path:
    raw = os.environ.get("HUSTLER_DATA_DIR", "").strip()
    if raw:
        target = Path(raw).resolve()
        target.mkdir(parents=True, exist_ok=True)
        return target
    if Path.cwd().name == "src-tauri":
        return Path(__file__).resolve().parents[3]
    return Path.cwd().resolve()


def _resolve_env_file() -> Path | None:
    data_env = resolve_data_dir() / ".env"
    if data_env.is_file():
        return data_env
    repo_env = Path(__file__).resolve().parents[3] / ".env"
    if repo_env.is_file():
        return repo_env
    return None


def _load_dotenv_if_needed() -> None:
    """Üretim/sidecar çalışmasında kök veya veri dizinindeki .env dosyasındaki API anahtarlarını yükler."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    env_file = _resolve_env_file()
    if env_file is None:
        return
    for raw_line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _init_llm_port(app: FastAPI) -> None:
    """GEMINI_API_KEY veya GROQ_API_KEY mevcutsa app.state.llm_port adaptörünü başlatır."""
    _load_dotenv_if_needed()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key or os.environ.get("GROQ_API_KEY", "").strip():
        app.state.llm_port = LLMPort(api_key=api_key, max_tokens=500_000)

# ---------------------------------------------------------------------------
# Session token — tek kaynak, sadece bu process'te yaşar
# ---------------------------------------------------------------------------
TOKEN_ENV_VAR = "HUSTLER_SESSION_TOKEN"
PORT_ENV_VAR = "HUSTLER_PORT"


def _load_session_token() -> str:
    """Token'ı ortamdan alır ve ortamdan siler (ffmpeg gibi çocuklar miras almasın)."""
    token = os.environ.pop(TOKEN_ENV_VAR, "")
    return token or secrets.token_urlsafe(32)


SESSION_TOKEN: str = _load_session_token()


def _get_free_port() -> int:
    """OS'ten boş bir port al (port=0 trick)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        return int(s.getsockname()[1])


def _resolve_port() -> int:
    raw = os.environ.get(PORT_ENV_VAR)
    if raw is None:
        return _get_free_port()
    port = int(raw)
    if not 1024 <= port <= 65535:
        raise ValueError(f"{PORT_ENV_VAR} out of range: {port}")
    return port


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.session_token = SESSION_TOKEN
    app.state.event_broker = EventBroker()
    app.state.running_jobs = {}
    app.state.cpu_budget = asyncio.Semaphore(1)
    
    # M2 Veri Katmanı Başlatma (HUSTLER_DB_PATH veya resolve_data_dir() kullanımı)
    env_db_path = os.environ.get("HUSTLER_DB_PATH", "").strip()
    if env_db_path:
        db_path = Path(env_db_path).resolve()
    else:
        db_path = resolve_data_dir() / "hustler_core.db"
    db = Database(db_path)
    await db.init()
    
    cache = YouTubeCache(db, ttl_seconds=3600)
    await cache.init_tables()
    
    job_repo = JobRepository(db)
    await job_repo.init_table()
    await job_repo.reap_zombies()

    script_repo = ScriptRepository(db)
    await script_repo.init_table()
    
    session_repo = ProjectSessionRepository(db)
    await session_repo.init_table()
    recovered_count = await session_repo.recover_interrupted_sessions()
    if recovered_count > 0:
        log.warn("sessions_recovered_on_startup", count=recovered_count)

    channel_repo = ChannelRepository(db)
    await channel_repo.init_table()
    automation_repo = ChannelAutomationRepository(db)
    await automation_repo.init_table()

    app.state.db = db
    app.state.cache = cache
    app.state.job_repo = job_repo
    app.state.script_repo = script_repo
    app.state.session_repo = session_repo
    app.state.channel_repo = channel_repo
    app.state.automation_repo = automation_repo
    _init_llm_port(app)

    from services.core.hustler.services.channel_automation import automation_loop
    from services.core.hustler.services.channel_sync import channel_sync_loop
    from services.core.hustler.tasks.scheduler import maintenance_loop
    maint_task = asyncio.create_task(
        maintenance_loop(db=db, cache_ttl_sec=3600, interval_sec=1800)
    )
    app.state.maintenance_task = maint_task
    auto_task: asyncio.Task[None] | None = None
    sync_task: asyncio.Task[None] | None = None
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        auto_task = asyncio.create_task(automation_loop(app, tick_sec=60))
        sync_task = asyncio.create_task(channel_sync_loop(app, tick_sec=180, channel_interval_sec=1200))
    app.state.automation_task = auto_task
    app.state.channel_sync_task = sync_task

    log.info("sidecar_started")  # token ve port burada bilinçli olarak yok
    yield
    # Kapanışta arka plan bakım görevini ve çalışan işleri iptal et
    for bg_task in (maint_task, auto_task, sync_task):
        if bg_task and not bg_task.done():
            bg_task.cancel()
            try:
                await bg_task
            except asyncio.CancelledError:
                pass

    running_jobs = getattr(app.state, "running_jobs", {})
    if isinstance(running_jobs, dict):
        for t in running_jobs.values():
            if hasattr(t, "done") and not t.done() and hasattr(t, "cancel"):
                t.cancel()
    await db.close()
    log.info("sidecar_stopped")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(title="Hustler Core", version="1.0.0", lifespan=lifespan)
app.state.session_token = SESSION_TOKEN

app.include_router(discovery_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(pipeline_router, prefix="/api/v1")
app.include_router(pipeline_alias_router, prefix="/api/v1")
app.include_router(diagnostics_router, prefix="/api/v1")
app.include_router(channels_router, prefix="/api/v1")

# ---------------------------------------------------------------------------
# RFC 7807 / RFC 9457 Problem Details hata işleyicileri
# ---------------------------------------------------------------------------
async def _problem_details_handler(request: Request, exc: Exception) -> JSONResponse:
    status_code = exc.status_code if isinstance(exc, HTTPException) else 500
    detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
    headers_extra = (exc.headers or {}) if isinstance(exc, HTTPException) else {}
    title = detail if isinstance(detail, str) else "HTTP Hatası"
    code = getattr(exc, "code", f"ERR_{status_code}")
    content = {
        "type": f"https://hustler.local/errors/{status_code}",
        "title": title,
        "status": status_code,
        "detail": str(detail),
        "instance": str(request.url.path),
        "code": code,
    }
    return JSONResponse(
        status_code=status_code,
        content=content,
        headers={**headers_extra, "Content-Type": "application/problem+json"},
    )


async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_server_error", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={
            "type": "https://hustler.local/errors/500",
            "title": "Sunucu İşlem Hatası",
            "status": 500,
            "detail": "Sunucu tarafında beklenmeyen bir hata oluştu. Güvenlik nedeniyle teknik detaylar gizlendi.",
            "instance": str(request.url.path),
            "code": "INTERNAL_SERVER_ERROR",
        },
        headers={"Content-Type": "application/problem+json"},
    )


app.add_exception_handler(HTTPException, _problem_details_handler)
app.add_exception_handler(Exception, _unhandled_exception_handler)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
async def health() -> dict[str, str]:
    """Sağlık yoklama — token gerektirmez."""
    return {"status": "ok"}


@app.get("/events", dependencies=[Depends(verify_token)])
async def sse_stream(request: Request) -> StreamingResponse:
    """Server-Sent Events — Tauri Event köprüsüne yayınlanır."""
    broker: EventBroker | None = getattr(request.app.state, "event_broker", None)
    if broker is None:
        async def _single_event() -> AsyncIterator[str]:
            yield "data: connected\n\n"

        return StreamingResponse(_single_event(), media_type="text/event-stream")

    return StreamingResponse(
        broker.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/v1/system/shutdown", dependencies=[Depends(verify_token)])
async def shutdown(request: Request) -> dict[str, str]:
    """
    K-807: Kontrollü ve Temiz Kapanış (Graceful Shutdown) Uç Noktası.
    - Yalnızca geçerli HUSTLER_SESSION_TOKEN ile tetiklenebilir.
    - DB üzerinde PRAGMA wal_checkpoint(TRUNCATE) çalıştırır ve veritabanını kapatır.
    - Uvicorn sunucusuna çıkış sinyali verir (server.should_exit = True).
    """
    log.info("graceful_shutdown_requested")
    db = getattr(request.app.state, "db", None)
    if db and hasattr(db, "checkpoint_truncate"):
        try:
            await db.checkpoint_truncate()
        except Exception as e:
            log.warning("shutdown_wal_checkpoint_failed", error=str(e))

    server = getattr(request.app.state, "server", None)

    async def _trigger_exit() -> None:
        await asyncio.sleep(0.15)
        if server:
            server.should_exit = True
        else:
            import signal
            import sys
            if sys.platform != "win32":
                os.kill(os.getpid(), signal.SIGTERM)
            else:
                loop = asyncio.get_running_loop()
                loop.stop()

    asyncio.create_task(_trigger_exit())
    return {"status": "shutting_down"}


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    port = _resolve_port()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    app.state.server = server
    server.run()

