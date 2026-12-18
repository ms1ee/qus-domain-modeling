"""Project paths, default model configurations and JSON helpers (PRD 2.6, 5.4, 5.5)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Directory layout
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"
CONFIG_DIR = OUTPUT_DIR / "config"
EXCEL_PATH = DATA_DIR / "epidemic_data.xlsx"

# Population of Hubei Province used to scale the real-data SEIR variables.
HUBEI_POPULATION = 58_500_000.0

# Isolation strategy configurations for the spatial model (PRD 2.4).
FULL_ISOLATION_KEY = "full_isolation"
ISOLATION_STRATEGIES = {
    "no_isolation": {
        "exposed_isolation_rate": 0.0,
        "infectious_isolation_rate": 0.0,
        "isolation_duration_days": 14,
    },
    "exposed_isolation_only": {
        "exposed_isolation_rate": 1.0 / 5.0,
        "infectious_isolation_rate": 0.0,
        "isolation_duration_days": 14,
    },
    "infectious_isolation_only": {
        "exposed_isolation_rate": 0.0,
        "infectious_isolation_rate": 1.0 / 3.0,
        "isolation_duration_days": 14,
    },
    FULL_ISOLATION_KEY: {
        "exposed_isolation_rate": 1.0 / 5.0,
        "infectious_isolation_rate": 1.0 / 3.0,
        "isolation_duration_days": 14,
    },
}


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in (
        IMAGE_DIR,
        SPATIAL_FRAME_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORT_DIR,
        CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def _json_default(value: Any) -> Any:
    """Convert numpy scalars to plain Python values for JSON serialisation."""
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serialisable")


def save_json(data: dict, path) -> str:
    """Write ``data`` to ``path`` as indented UTF-8 JSON and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)
    return str(target)


def load_json(path) -> dict:
    """Read a JSON configuration file.

    Raises:
        ValueError: if the file content is not valid JSON or not an object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Configuration file {path} must contain a JSON object")
    return data


def build_configuration_snapshot() -> dict:
    """Return all default model parameters as one JSON-serialisable dictionary."""
    return {
        "hubei_population": HUBEI_POPULATION,
        "SI": dict(SI_DEFAULTS),
        "SIR": dict(SIR_DEFAULTS),
        "SEIR": dict(SEIR_DEFAULTS),
        "isolation_SEIR": dict(ISOLATION_DEFAULTS),
        "spatial_brownian": dict(SPATIAL_DEFAULTS),
        "isolation_strategies": ISOLATION_STRATEGIES,
    }
