from pathlib import Path
import sys

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

if getattr(sys, 'frozen', False):
    BACKEND_DIR = Path(sys._MEIPASS)
else:
    BACKEND_DIR = Path(__file__).resolve().parent
    
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from storage.db import init_db
from api.analyze import router as analyze_router
from api.fix import router as fix_router
from api.tweak import router as tweak_router
from api.action import router as action_router
from api.storage_routes import router as storage_router
from api.system_routes import router as system_router
from api.optimizer_routes import router as optimizer_router
from api.intelligence_routes import router as intelligence_router
from api.simulation_routes import router as simulation_router
from api.security_routes import router as security_router
from api.security_alerts_routes import router as security_alerts_router
from api.security_monitor_routes import router as monitor_router
from security.security_monitor import start_security_monitor
from api.sentinel_routes import router as sentinel_router, start_broadcast_task
from api.autonomy_routes import router as autonomy_router
from intelligence.config import DRY_RUN
from intelligence.monitor_loop import MonitorLoop
from utils.logger import get_logger

monitor = MonitorLoop(interval=15)
logger = get_logger("api")
app = FastAPI()


@app.middleware("http")
async def add_error_handling(request: Request, call_next):
    try:
        response = await call_next(request)
        return response
    except Exception as exc:
        logger.exception("Unhandled error")
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.on_event("startup")
def startup_event():
    print(f"GLOBAL DEFAULT DRY MODE: {DRY_RUN}")
    if DRY_RUN:
        print("WARNING: GLOBAL DRY_RUN IS ENABLED. Defaulting to safe simulation.")
        print("PER-REQUEST OVERRIDES ARE NOW ACTIVE VIA ExecutionContext.")
        print("=" * 50)
        print("SYSTEM RUNNING IN SAFE SIMULATION MODE")
        print("=" * 50)
    init_db()


@app.on_event("startup")
def start_monitor():
    monitor.start()

@app.on_event("startup")
def start_sentinel_ws():
    start_broadcast_task()


@app.on_event("startup")
def start_security_loop():
    import threading

    thread = threading.Thread(target=start_security_monitor, daemon=True)
    thread.start()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*", "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyze_router)
app.include_router(fix_router)
app.include_router(tweak_router)
app.include_router(action_router)
app.include_router(storage_router)
app.include_router(system_router)
app.include_router(optimizer_router)
app.include_router(intelligence_router)
app.include_router(simulation_router)
app.include_router(security_router)
app.include_router(security_alerts_router)
app.include_router(monitor_router)
app.include_router(sentinel_router)
app.include_router(autonomy_router)

from api.training_routes import router as training_router
app.include_router(training_router)

from api.trace_routes import router as trace_router
app.include_router(trace_router)

from api.report_routes import router as report_router
app.include_router(report_router)

from fastapi.staticfiles import StaticFiles

frontend_dist = (BACKEND_DIR / "frontend_dist").resolve()
if not (frontend_dist / "index.html").exists() and not getattr(sys, "frozen", False):
    alt_dist = (BACKEND_DIR.parent / "frontend_new" / "dist").resolve()
    if (alt_dist / "index.html").exists():
        frontend_dist = alt_dist

if (frontend_dist / "index.html").exists():
    assets_dir = frontend_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend_assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        if full_path:
            candidate = (frontend_dist / full_path).resolve()
            if str(candidate).startswith(str(frontend_dist)) and candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(frontend_dist / "index.html"))
