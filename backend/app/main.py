import asyncio
import hmac
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.config import (
    COMMAND_API_KEY,
    CORS_ORIGINS,
    DEFAULT_OFFICER_PIN,
    ENABLE_EXTERNAL_DATA,
    SATELLITE_CACHE_TTL_SECONDS,
    UPLOAD_DIR,
    logger,
)
from app.database import Base, SessionLocal, engine, get_db, is_sqlite
from app.routers import (
    auth,
    complaints,
    demo,
    diagnostics,
    geography,
    incidents,
    institutions,
    realtime,
    resources,
    satellite,
    school,
    simulation_lab,
)
from app.seed import seed_initial_data
from app.services.auth_service import hash_secret
from app.services.diagnostics_log import install_log_capture
from app.services.disaster_simulation_engine import disaster_simulation_manager
from app.services.realtime_processor import realtime_processor
from app.services.road_graph import get_road_graph
from app.services.satellite_alerts import scan_and_ingest_satellite_alerts
from app.services.sensor_simulator import sensor_simulator
from app.services.ws_manager import ws_manager

APP_VERSION = "2.0.0-chennai"


def _ensure_sqlite_migrations() -> None:
    """Add any model columns missing from an older SQLite file (non-destructive ALTER TABLE ADD COLUMN)."""
    if not is_sqlite:
        return
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                coltype = col.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {coltype}'))
                logger.info("Migrated: added %s.%s", table.name, col.name)
            existing_indexes = {idx["name"] for idx in insp.get_indexes(table.name)}
            for idx in table.indexes:
                if idx.name and idx.name not in existing_indexes:
                    cols_sql = ", ".join(f'"{c.name}"' for c in idx.columns)
                    unique_sql = "UNIQUE " if idx.unique else ""
                    conn.execute(
                        text(f'CREATE {unique_sql}INDEX IF NOT EXISTS "{idx.name}" ON "{table.name}" ({cols_sql})')
                    )
                    logger.info("Migrated: created index %s on %s", idx.name, table.name)
        conn.execute(text("UPDATE operators SET pin_hash = :ph WHERE pin_hash IS NULL"),
                     {"ph": hash_secret(DEFAULT_OFFICER_PIN)})


def _ensure_chennai_gis_imported() -> None:
    """First start on a fresh DB: load the bundled Chennai OSM/DataMeet layers into SQLite."""
    from app.models_chennai import ChennaiSchool

    db = SessionLocal()
    try:
        if db.query(ChennaiSchool).first():
            return
    finally:
        db.close()
    try:
        from scripts.import_data import import_all  # noqa: WPS433 (runtime import of a script module)

        report = import_all()
        logger.info("Imported Chennai GIS layers: %s", {k: v.get("total_in_db") for k, v in (report.get("tables") or {}).items()})
    except Exception as exc:
        logger.error("Chennai GIS import failed (map layers and zone/ward lookup degraded): %s", exc)


def _run_sensor_tick_sync() -> None:
    readings = sensor_simulator.generate_tick()
    db = SessionLocal()
    try:
        for reading in readings:
            realtime_processor.process_sensor_reading(db=db, raw_payload=reading, broadcast=True)
    finally:
        db.close()


async def _sensor_simulation_loop() -> None:
    sensor_simulator.running = True
    try:
        while True:
            await asyncio.sleep(sensor_simulator.interval_seconds)
            try:
                if ws_manager.active_count > 0 or any(n.scenario != "normal" for n in sensor_simulator.nodes.values()):
                    await asyncio.to_thread(_run_sensor_tick_sync)
                else:
                    sensor_simulator.generate_tick()
            except Exception:  # one bad tick must not kill the loop
                logger.exception("Sensor simulation tick failed")
    finally:
        sensor_simulator.running = False


def _step_disaster_simulation_sync() -> None:
    db = SessionLocal()
    try:
        disaster_simulation_manager.step_forward(db)
    finally:
        db.close()


async def _disaster_simulation_loop() -> None:
    import time

    last_step_at = time.monotonic()
    while True:
        await asyncio.sleep(0.5)
        if disaster_simulation_manager.status != "RUNNING":
            last_step_at = time.monotonic()
            continue
        interval = max(0.35, 2.5 / max(0.5, disaster_simulation_manager.speed))
        now_mono = time.monotonic()
        if now_mono - last_step_at >= interval:
            last_step_at = now_mono
            try:
                await asyncio.to_thread(_step_disaster_simulation_sync)
            except Exception:
                logger.exception("Disaster simulation step loop failed")


def _scan_satellite_alerts_sync() -> None:
    db = SessionLocal()
    try:
        scan_and_ingest_satellite_alerts(db)
    finally:
        db.close()


async def _satellite_alert_monitor_loop() -> None:
    interval = max(120.0, float(SATELLITE_CACHE_TTL_SECONDS))
    while True:
        await asyncio.sleep(interval)
        if not ENABLE_EXTERNAL_DATA:
            continue
        try:
            await asyncio.to_thread(_scan_satellite_alerts_sync)
        except Exception:
            logger.exception("Automatic satellite alert monitor failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    install_log_capture()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_migrations()
    _ensure_chennai_gis_imported()
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    get_road_graph()

    ws_manager.set_loop(asyncio.get_running_loop())
    sim_task = asyncio.create_task(_sensor_simulation_loop()) if sensor_simulator.enabled else None
    lab_task = asyncio.create_task(_disaster_simulation_loop())
    sat_task = asyncio.create_task(_satellite_alert_monitor_loop()) if ENABLE_EXTERNAL_DATA else None
    try:
        yield
    finally:
        if sim_task is not None:
            sim_task.cancel()
            with suppress(asyncio.CancelledError):
                await sim_task
        lab_task.cancel()
        with suppress(asyncio.CancelledError):
            await lab_task
        if sat_task is not None:
            sat_task.cancel()
            with suppress(asyncio.CancelledError):
                await sat_task


app = FastAPI(
    title="Chennai Schools & Colleges Disaster Command Center API",
    description=(
        "Six-agent emergency response for Chennai: Disaster Intel → Risk Scoring → Planning & Troop Assignment "
        "→ Pathway → ETA → Clearance Time. Citizen complaint portal + officer command center."
    ),
    version=APP_VERSION,
    lifespan=lifespan,
)

_PUBLIC_PATHS = {"/", "/health", "/docs", "/openapi.json", "/redoc"}


@app.middleware("http")
async def optional_api_key_guard(request: Request, call_next):
    """When COMMAND_API_KEY is set, every route except health/docs needs X-API-Key or Bearer."""
    if COMMAND_API_KEY and request.url.path not in _PUBLIC_PATHS and request.method != "OPTIONS":
        provided = request.headers.get("X-API-Key", "")
        if not provided:
            auth_hdr = request.headers.get("Authorization", "")
            if auth_hdr.lower().startswith("bearer "):
                provided = auth_hdr[7:].strip()
        if not provided or not hmac.compare_digest(provided, COMMAND_API_KEY):
            logger.warning("Unauthorized request blocked on %s", request.url.path)
            return JSONResponse(status_code=401, content={"detail": "Invalid or missing API key."})
    return await call_next(request)


allow_all = "*" in CORS_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if allow_all else CORS_ORIGINS,
    allow_credentials=not allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (incidents, resources, demo, realtime, school, geography, auth, complaints, institutions, diagnostics, satellite, simulation_lab):
    app.include_router(r.router)


@app.get("/")
def root():
    return {
        "status": "ONLINE",
        "system": "Chennai Schools & Colleges Disaster Command Center",
        "city": "Chennai (Greater Chennai Corporation + CMA)",
        "agents": [
            "1 Disaster Intel", "2 Risk Scoring", "3 Planning & Troop Assignment", "4 Pathway", "5 ETA", "6 Clearance Time",
        ],
        "version": APP_VERSION,
        "auth_enabled": bool(COMMAND_API_KEY),
    }


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    g = get_road_graph().status()
    return {"status": "healthy", "database": "connected", "road_graph_nodes": g["nodes"]}
