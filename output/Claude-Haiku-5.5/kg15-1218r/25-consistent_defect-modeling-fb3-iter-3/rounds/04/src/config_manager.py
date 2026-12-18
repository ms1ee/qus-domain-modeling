"""Project paths, directory creation and JSON configuration I/O."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CONFIG_DIR = BASE_DIR / "config"
OUTPUT_DIR = BASE_DIR / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
MODEL_CONFIG_FILE = CONFIG_DIR / "model_config.json"


def ensure_directories() -> None:
    """Create all input-independent output directories."""
    for directory in (
        DATA_DIR,
        CONFIG_DIR,
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def _json_default(obj: Any) -> Any:
    """Convert numpy scalars/arrays and other non-JSON types."""
    if hasattr(obj, "tolist"):
        return obj.tolist()
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (set, tuple)):
        return list(obj)
    raise TypeError(f"object of type {type(obj).__name__} is not JSON serialisable")


def save_json(data: Dict[str, Any], path) -> str:
    """Write a dictionary as indented JSON."""
    os.makedirs(os.path.dirname(os.path.abspath(str(path))), exist_ok=True)
    with open(str(path), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=_json_default)
    return str(path)


def load_json(path) -> Dict[str, Any]:
    """Read a JSON file; raises FileNotFoundError or ValueError on failure."""
    with open(str(path), "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return data


def save_configuration(configs: Dict[str, Any], path=MODEL_CONFIG_FILE) -> str:
    """Persist the model parameter configuration."""
    return save_json(configs, path)


def load_configuration(path: Optional[object] = None) -> Dict[str, Any]:
    """Load a configuration file; returns an empty dict if it does not exist."""
    target = Path(path) if path is not None else MODEL_CONFIG_FILE
    if not target.exists():
        return {}
    return load_json(target)
