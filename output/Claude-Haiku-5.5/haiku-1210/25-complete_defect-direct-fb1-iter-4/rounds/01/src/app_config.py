"""Project paths, default configuration and JSON configuration handling."""
import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

DEFAULT_CONFIG = {
    "si": {"N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
           "days": 200, "dt": 1.0},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
            "R0": 0, "days": 100, "dt": 1.0},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": None,
             "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
             "latent_infectiousness": 0.0},
    "isolation": {"N": 10000, "beta": 0.5, "sigma": 0.2, "gamma": 0.1,
                  "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007,
                  "lambda_val": 0.05, "deltaH": 0.05, "alpha": 0.05,
                  "S0": None, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0,
                  "R0": 0, "days": 70, "dt": 0.1},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
                "beta": 0.04, "sigma_rate": 0.1, "gamma": 0.1,
                "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
                "days": 100, "dt": 1.0, "initial_infected": 10,
                "transmission_range": 2.0, "isolation_enabled": True,
                "seed": 42, "frame_interval": 5},
    "data": {"population": 58500000, "latent_days": 5, "fit_dt": 0.25},
}


def _deep_merge(base, override):
    """Recursively merge ``override`` into ``base`` (in place)."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def load_config(path=None):
    """Return the default configuration, optionally overridden by a JSON file.

    Unreadable or malformed files are reported and the defaults are used.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read configuration %s (%s); using defaults",
                       path, exc)
        return config
    if not isinstance(user_config, dict):
        logger.warning("configuration %s is not a JSON object; using defaults",
                       path)
        return config
    return _deep_merge(config, user_config)


def save_config(config, path):
    """Write the configuration as formatted JSON, creating directories."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
    return target


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (CONFIG_DIR, DATA_DIR, IMAGES_DIR, FRAMES_DIR,
                      DATA_OUT_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
