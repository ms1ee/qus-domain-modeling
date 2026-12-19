"""Project paths, default file locations and JSON helpers."""

import json
import os

import numpy as np

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

EPIDEMIC_EXCEL_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
RAW_CSV_PATH = os.path.join(DATA_DIR, "raw_data.csv")
MODEL_CONFIG_PATH = os.path.join(CONFIG_DIR, "model_parameters.json")

# Hubei Province population used to derive susceptible counts from real data.
HUBEI_POPULATION = 58_500_000
# Number of data rows the Hubei COVID-19 workbook is expected to contain.
EXPECTED_DATA_ROWS = 77


def ensure_directories():
    """Create every output and data directory used by the program."""
    for directory in (
        DATA_DIR,
        CONFIG_DIR,
        OUTPUT_DIR,
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        os.makedirs(directory, exist_ok=True)


def _json_default(obj):
    """Convert numpy objects into JSON-serialisable Python objects."""
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serialisable")


def save_json(data, path):
    """Write ``data`` to ``path`` as formatted JSON, creating directories."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)
    return path


def load_json(path):
    """Read and return the JSON document stored at ``path``."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
