"""Project paths, output directory setup, and configuration/file helper functions."""

import json
import os

import numpy as np

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# Input data
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")

# Configuration files (JSON)
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
MODEL_CONFIG_PATH = os.path.join(CONFIG_DIR, "model_params.json")

# Output tree (see PRD section 5.5)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
DATA_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

# Hubei Province population used for the real-data modelling
HUBEI_POPULATION = 58_500_000

ALL_DIRECTORIES = (
    DATA_DIR,
    CONFIG_DIR,
    OUTPUT_DIR,
    IMAGES_DIR,
    FRAMES_DIR,
    DATA_OUTPUT_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)


def ensure_directories():
    """Create every project directory that the program writes to."""
    for directory in ALL_DIRECTORIES:
        os.makedirs(directory, exist_ok=True)


def _json_default(value):
    """Convert numpy scalars/arrays to plain Python objects for JSON output."""
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"object of type {type(value).__name__} is not JSON serialisable")


def load_json_config(path):
    """Load a JSON configuration file and return its content as a dict.

    Raises ValueError when the file is missing or malformed.
    """
    if not os.path.isfile(path):
        raise ValueError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"malformed JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return data


def save_json_config(path, data):
    """Write a dictionary to a JSON file, creating parent directories if needed."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)
    return path


def write_text_lines(path, lines):
    """Write an iterable of strings to a UTF-8 text file (one line per item)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for line in lines:
            handle.write(f"{line}\n")
    return path
