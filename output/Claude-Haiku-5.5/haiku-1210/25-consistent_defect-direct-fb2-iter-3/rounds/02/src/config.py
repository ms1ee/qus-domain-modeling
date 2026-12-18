"""Project paths, PRD default parameters, logging and JSON helpers."""

import json
import logging
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
DATA_DIR = ROOT_DIR / "data"
RAW_EXCEL_PATH = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = ROOT_DIR / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000

PRD_PARAMETERS = {
    "si": {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0},
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0, "latent_transmission": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.05, "q": 1e-6, "deltaI": 0.13,
        "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05, "alpha": 0.1,
        "E0": 5, "I0": 5, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0, "initial_infected": 5,
        "transmission_distance": 4.0, "frame_interval": 5, "seed": 42,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_days": 5,
        "split_ratio": 0.67,
        "estimation_method": "least_squares",
    },
}


def setup_logging(level=logging.INFO):
    """Configure console logging for the whole program."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def ensure_output_dirs():
    """Create the output directory tree if it does not exist."""
    for directory in (IMAGES_DIR, SPATIAL_FRAMES_DIR, DATA_OUT_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


class _NumpyEncoder(json.JSONEncoder):
    """JSON encoder that understands numpy scalars and arrays."""

    def default(self, obj):  # noqa: D102
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return super().default(obj)


def save_json(path, data):
    """Write ``data`` as indented JSON and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, cls=_NumpyEncoder)
    return path


def load_json(path):
    """Read a JSON file and return the parsed object."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
