"""Project paths, default parameter sets and JSON configuration helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

# Project layout -------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
EPIDEMIC_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = PROJECT_ROOT / "config"
PARAMETER_FILE = CONFIG_DIR / "model_parameters.json"

# Hubei Province population (approximate, 2020 census order of magnitude).
HUBEI_POPULATION = 58_500_000


def default_parameters() -> dict[str, dict[str, Any]]:
    """Return a fresh copy of every model's default parameter set."""
    return {
        "si": dict(SI_DEFAULTS),
        "sir": dict(SIR_DEFAULTS),
        "seir": dict(SEIR_DEFAULTS),
        "isolation": dict(ISOLATION_DEFAULTS),
        "spatial": dict(SPATIAL_DEFAULTS),
    }


def ensure_output_dirs() -> None:
    """Create every output and configuration directory if it is missing."""
    for directory in (
        IMAGE_DIR,
        FRAME_DIR,
        PROCESSED_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
        CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def save_default_config(path: Path | str = PARAMETER_FILE) -> Path:
    """Write the default parameter sets to a JSON file and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", encoding="utf-8") as handle:
            json.dump(default_parameters(), handle, indent=2)
    except OSError as exc:
        raise OSError(f"cannot write configuration file {path}: {exc}") from exc
    return path


def load_parameters(path: Path | str = PARAMETER_FILE) -> dict[str, dict[str, Any]]:
    """Load JSON parameter overrides on top of the defaults.

    Missing files return the defaults. Malformed content raises ValueError.
    """
    params = default_parameters()
    path = Path(path)
    if not path.exists():
        return params
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read parameter file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"parameter file {path} must contain a JSON object")
    for section, values in data.items():
        if not isinstance(values, dict):
            raise ValueError(f"section '{section}' in {path} must be a JSON object")
        params.setdefault(section, {}).update(values)
    return params
