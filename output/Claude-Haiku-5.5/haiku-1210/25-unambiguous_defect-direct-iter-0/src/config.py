"""Project configuration: paths, run settings, logging and JSON helpers.

Model-specific default parameters live in each model module (for example
``models.isolation_seir_model.DEFAULT_CONFIG``). This module holds the
settings used by the orchestration layer and the project directory layout.
"""

import copy
import json
import logging
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

LOGGER_NAME = "epidemic"

# Run-level settings used by main.py. They can be overridden by placing a
# JSON file at <root>/config/run_settings.json with any subset of these keys.
DEFAULT_RUN_SETTINGS = {
    # Total population of Hubei Province used to derive S = N - C - E.
    "population": 58500000,
    # Look-ahead window (days) used to estimate the exposed compartment E.
    "latent_days": 5,
    # Save a spatial animation frame every N days.
    "frame_interval": 2,
    # Random seeds for the spatial isolation strategy comparison.
    "spatial_seeds": [1, 2, 3],
    # Relative parameter changes used by the sensitivity analysis.
    "sensitivity_changes": [-0.2, -0.1, 0.1, 0.2],
}


def build_paths(root=None):
    """Return a dictionary of absolute project paths.

    Parameters
    ----------
    root : str or Path, optional
        Project root directory. Defaults to the parent of ``src/``.
    """
    root_path = Path(root).resolve() if root else PROJECT_ROOT
    output = root_path / "output"
    return {
        "root": root_path,
        "raw_data": root_path / "data" / "epidemic_data.xlsx",
        "backup": root_path / "data" / "backup",
        "output": output,
        "images": output / "images",
        "frames": output / "images" / "spatial_spread_frames",
        "processed": output / "data",
        "results": output / "results",
        "reports": output / "reports",
    }


def ensure_directories(paths):
    """Create all output directories that do not exist yet."""
    skip = {"root", "raw_data"}
    for key, path in paths.items():
        if key not in skip:
            Path(path).mkdir(parents=True, exist_ok=True)


def load_json_config(path, defaults):
    """Load a JSON configuration file merged over ``defaults``.

    A missing or malformed file never raises: the defaults are returned and
    a warning is logged.
    """
    merged = copy.deepcopy(defaults)
    file_path = Path(path)
    if not file_path.is_file():
        return merged
    try:
        with open(file_path, "r", encoding="utf-8") as handle:
            user_values = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logging.getLogger(LOGGER_NAME).warning(
            "Could not read configuration %s (%s); using defaults.", file_path, exc)
        return merged
    if not isinstance(user_values, dict):
        logging.getLogger(LOGGER_NAME).warning(
            "Configuration %s must contain a JSON object; using defaults.", file_path)
        return merged
    merged.update(user_values)
    return merged


def save_json(data, path):
    """Write ``data`` as an indented JSON file (non-JSON types are stringified)."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, default=str)
    return file_path


def setup_logging(log_file=None, level=logging.INFO):
    """Configure the project logger (console and optional file output)."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    if not logger.handlers:
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        logger.addHandler(stream)
    if log_file is not None:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, mode="w", encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    return logger
