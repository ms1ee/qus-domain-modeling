"""Project paths, default model parameters and JSON configuration helpers."""

import copy
import json
import logging
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
BACKUP_DIR = DATA_DIR / "backup"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.1, "deltaH": 0.05,
        "alpha": 0.1, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0,
        "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.2, "gamma": 0.1,
        "v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 120, "dt": 1.0, "initial_infected": 10, "frame_interval": 5,
        "seed": 42,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_days": 5,
        "train_fraction": 0.8,
    },
    "sensitivity": {
        "factors": [0.5, 0.8, 1.0, 1.2, 1.5],
    },
}

ALL_DIRECTORIES = (
    DATA_DIR, BACKUP_DIR, CONFIG_DIR, OUTPUT_DIR, IMAGES_DIR, FRAMES_DIR,
    PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR,
)

logger = logging.getLogger(__name__)


def ensure_directories():
    """Create all input/output directories used by the project."""
    for directory in ALL_DIRECTORIES:
        directory.mkdir(parents=True, exist_ok=True)


def setup_logging(level=logging.INFO):
    """Configure console logging for the whole program."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def deep_merge(base, override):
    """Return a new dict with ``override`` merged recursively into ``base``."""
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path=CONFIG_FILE):
    """Load JSON parameters, falling back to the defaults on any problem."""
    path = Path(path)
    if not path.is_file():
        logger.info("configuration file %s not found; using defaults", path)
        return copy.deepcopy(DEFAULT_PARAMETERS)
    try:
        with path.open("r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("cannot read configuration %s (%s); using defaults", path, exc)
        return copy.deepcopy(DEFAULT_PARAMETERS)
    if not isinstance(user_config, dict):
        logger.warning("configuration %s is not a JSON object; using defaults", path)
        return copy.deepcopy(DEFAULT_PARAMETERS)
    return deep_merge(DEFAULT_PARAMETERS, user_config)


def save_config(config, path=CONFIG_FILE):
    """Write the configuration dictionary as formatted JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return path
