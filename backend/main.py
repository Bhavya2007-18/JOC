from pathlib import Path
import sys

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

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
from intelligence.config import DRY_RUN, SNAPSHOT_INTERVAL_SECONDS
from intelligence.monitor_loop import MonitorLoop
from utils.frontend import UI_MISSING_PAGE, find_ui
from utils.local_guard import DEV_ORIGINS, LocalOnlyMiddleware
from utils.logger import get_logger

monitor = MonitorLoop(interval=SNAPSHOT_INTERVAL_SECONDS)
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
    allow_origins=list(DEV_ORIGINS),
    allow_methods=["*"],
    allow_headers=["*"],
)
# Added last so it runs first, before CORS and any route.
app.add_middleware(LocalOnlyMiddleware)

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

ui_folders = [(BACKEND_DIR / "frontend_dist").resolve()]
if not getattr(sys, "frozen", False):
    ui_folders.append((BACKEND_DIR.parent / "frontend_new" / "dist").resolve())
frontend_dist = find_ui(ui_folders)

if frontend_dist:
    app.mount("/assets", StaticFiles(directory=str(frontend_dist / "assets")), name="frontend_assets")
else:
    logger.warning("The UI has not been built. Run `npm install` and `npm run build` in frontend_new.")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    if frontend_dist is None:
        return HTMLResponse(UI_MISSING_PAGE, status_code=503)
    if full_path:
        candidate = (frontend_dist / full_path).resolve()
        if candidate.is_relative_to(frontend_dist) and candidate.is_file():
            return FileResponse(str(candidate))
    return FileResponse(str(frontend_dist / "index.html"))
