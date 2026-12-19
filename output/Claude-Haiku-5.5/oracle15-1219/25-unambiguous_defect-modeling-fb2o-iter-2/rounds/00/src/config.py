"""Project configuration: default parameters, JSON loading, output paths and file helpers."""

import copy
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Default parameter set taken from the PRD. Every model section may be overridden
# by a JSON configuration file passed on the command line.
DEFAULT_CONFIG = {
    # Hubei Province population used to derive S = N - cumulative confirmed cases.
    "population": 58500000,
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 0.1},
    "sir": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
            "days": 100, "dt": 0.1},
    "seir": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": None,
             "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
             "infectious_during_latent": False, "latent_infectiousness": 0.5},
    "isolation_seir": {"N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
                       "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
                       "alpha": 0.2, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
                       "H0": 0, "R0": 0, "days": 70, "dt": 0.1},
    "spatial": {"grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
                "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
                "v1": 0.2, "v2": 0.3333333333, "isolation_duration": 14, "days": 100,
                "dt": 1.0, "initial_infected": 10, "seed": 42},
    "data": {"latent_days": 5},
    "estimation": {"method": "least_squares", "max_iterations": 200, "tolerance": 1e-8,
                   "dt": 0.2, "train_fraction": 0.8},
    "sensitivity": {"variations": [-0.2, -0.1, 0.1, 0.2]},
}


def deep_merge(base, override):
    """Return a new dictionary where ``override`` values replace those in ``base`` recursively."""
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path=None):
    """Load configuration from a JSON file merged over the defaults.

    Raises ValueError for malformed JSON or a non-object document, and OSError
    if the file cannot be read.
    """
    if path is None:
        return copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in configuration file {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    logger.info("Loaded configuration from %s", path)
    return deep_merge(DEFAULT_CONFIG, loaded)


def save_config(settings, path):
    """Write the configuration dictionary to a JSON file (configuration output)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(settings, handle, indent=2, ensure_ascii=False)
    return path


def ensure_output_dirs():
    """Create every output directory listed in the PRD output structure."""
    for directory in (OUTPUT_DIR, IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR,
                      RESULTS_DIR, REPORTS_DIR, DATA_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def write_text_lines(path, lines):
    """Write a list of text lines to ``path`` (UTF-8) and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
