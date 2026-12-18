"""Project paths and JSON configuration helpers."""

import json
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FILE = os.path.join(PROJECT_ROOT, "data", "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")

# Total population of Hubei Province used to convert cumulative counts into S, E, I, R.
HUBEI_POPULATION = 58500000


def output_paths(output_dir=OUTPUT_DIR):
    """Create the output directory tree described in the PRD and return its paths."""
    root = output_dir
    paths = {
        "root": root,
        "images": os.path.join(root, "images"),
        "frames": os.path.join(root, "images", "spatial_spread_frames"),
        "data": os.path.join(root, "data"),
        "results": os.path.join(root, "results"),
        "reports": os.path.join(root, "reports"),
        "config": os.path.join(root, "config"),
    }
    for path in paths.values():
        os.makedirs(path, exist_ok=True)
    return paths


def load_config(path=None):
    """Load a JSON file of per-model parameter overrides.

    Returns an empty dict (meaning: use built-in defaults) when no path is given
    or when the file cannot be read or parsed.
    """
    if path is None:
        return {}
    if not os.path.isfile(path):
        logger.warning("config file %s not found; using built-in defaults", path)
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read config file %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("config file %s must contain a JSON object", path)
        return {}
    return data


def save_config(cfg, path):
    """Write a configuration dictionary to a JSON file."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
    return path
