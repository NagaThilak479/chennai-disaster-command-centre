import logging
import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("disaster_command")


def _resolve_database_url(raw_url: str) -> str:
    """Resolve relative sqlite:///./... URLs against BACKEND_DIR so DB path is CWD-independent."""
    if raw_url.startswith("sqlite:///./"):
        rel_path = raw_url.removeprefix("sqlite:///./")
        abs_path = (BACKEND_DIR / rel_path).resolve()
        return f"sqlite:///{abs_path.as_posix()}"
    return raw_url


DEFAULT_DB_PATH = (BACKEND_DIR / "disaster_command.db").resolve()
DATABASE_URL = _resolve_database_url(
    os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")
)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
COMMAND_API_KEY = os.getenv("COMMAND_API_KEY", "").strip()
OFFICER_AUTH_SECRET = os.getenv("OFFICER_AUTH_SECRET", "chennai-dcc-dev-officer-secret-change-me").strip()
DEFAULT_OFFICER_PIN = os.getenv("DEFAULT_OFFICER_PIN", "Officer@2026")
UPLOAD_DIR = (BACKEND_DIR / "uploads" / "complaints").resolve()

_raw_cors = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
CORS_ORIGINS = [origin.strip() for origin in _raw_cors.split(",") if origin.strip()]

# Phase 4 + Part 7: Sensor Simulation & Real-Time Monitoring Configuration
ENABLE_SENSOR_SIMULATION = os.getenv("ENABLE_SENSOR_SIMULATION", "true").strip().lower() in {"1", "true", "yes"}
SENSOR_SIM_INTERVAL_SECONDS = max(0.2, float(os.getenv("SENSOR_SIM_INTERVAL_SECONDS", "3.0")))
SENSOR_ML_COOLDOWN_SECONDS = max(1.0, float(os.getenv("SENSOR_ML_COOLDOWN_SECONDS", "15.0")))
SENSOR_STALE_SECONDS = max(5.0, float(os.getenv("SENSOR_STALE_SECONDS", "20.0")))

# Part 3: External Real-World Public Data Configuration
ENABLE_EXTERNAL_DATA = os.getenv("ENABLE_EXTERNAL_DATA", "true").strip().lower() in {"1", "true", "yes"}
EXTERNAL_API_TIMEOUT_SECONDS = max(1.0, float(os.getenv("EXTERNAL_API_TIMEOUT_SECONDS", "3.5")))
EXTERNAL_CACHE_TTL_SECONDS = max(30, int(os.getenv("EXTERNAL_CACHE_TTL_SECONDS", "180")))

# Part 8: Configurable Early-Warning Thresholds
EARLY_WARNING_THRESHOLDS = {
    "rainfall_warning_mm_hr": float(os.getenv("EW_RAINFALL_WARNING", "20.0")),
    "rainfall_critical_mm_hr": float(os.getenv("EW_RAINFALL_CRITICAL", "50.0")),
    "water_level_warning_m": float(os.getenv("EW_WATER_WARNING", "2.0")),
    "water_level_critical_m": float(os.getenv("EW_WATER_CRITICAL", "3.5")),
    "temperature_warning_c": float(os.getenv("EW_TEMP_WARNING", "40.0")),
    "temperature_critical_c": float(os.getenv("EW_TEMP_CRITICAL", "55.0")),
    "soil_moisture_warning_pct": float(os.getenv("EW_SOIL_WARNING", "65.0")),
    "soil_moisture_critical_pct": float(os.getenv("EW_SOIL_CRITICAL", "85.0")),
    "river_discharge_warning_m3s": float(os.getenv("EW_DISCHARGE_WARNING", "150.0")),
    "river_discharge_critical_m3s": float(os.getenv("EW_DISCHARGE_CRITICAL", "400.0")),
}

# Chennai defaults (Greater Chennai Corporation, Ripon Building). Used when a request omits coordinates.
CHENNAI_DEFAULT_LAT = 13.0827
CHENNAI_DEFAULT_LNG = 80.2707

# Pathway agent: the local OSM road graph is always used first. The public OSRM server is optional.
ENABLE_OSRM = os.getenv("ENABLE_OSRM", "false").strip().lower() in {"1", "true", "yes"}
OSRM_BASE_URL = os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org")
OSRM_TIMEOUT_SECONDS = max(1.0, float(os.getenv("OSRM_TIMEOUT_SECONDS", "4.0")))
OSRM_CACHE_TTL_SECONDS = max(0, int(os.getenv("OSRM_CACHE_TTL_SECONDS", "15")))

# Part B/C/D: Satellite & Earth Observation Intelligence (Server-side secrets only)
NASA_FIRMS_MAP_KEY = os.getenv("NASA_FIRMS_MAP_KEY", "").strip()
SATELLITE_CACHE_TTL_SECONDS = max(60, int(os.getenv("SATELLITE_CACHE_TTL_SECONDS", "300")))
SATELLITE_TIMEOUT_SECONDS = max(2.0, float(os.getenv("SATELLITE_TIMEOUT_SECONDS", "6.0")))
