"""Project paths and JSON configuration loading."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

LOGGER = logging.getLogger(__name__)

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
CONFIG_PATH = SRC_DIR / "config" / "model_config.json"
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

SECTION_NAMES = (
    "si",
    "sir",
    "seir",
    "isolation_seir",
    "spatial",
    "data",
    "estimation",
    "sensitivity",
)


def load_config(path: Optional[object] = None) -> Dict[str, Any]:
    """Load the JSON configuration file.

    Returns an empty dictionary (so that model defaults apply) if the file is
    missing or malformed; problems are logged instead of raised.
    """
    cfg_path = Path(path) if path else CONFIG_PATH
    if not cfg_path.is_file():
        LOGGER.warning("Configuration file not found (%s); using model defaults", cfg_path)
        return {}
    try:
        with cfg_path.open("r", encoding="utf-8") as handle:
            cfg = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("Could not read configuration %s: %s", cfg_path, exc)
        return {}
    if not isinstance(cfg, dict):
        LOGGER.error("Configuration root must be a JSON object; using defaults")
        return {}
    for name in SECTION_NAMES:
        if name in cfg and not isinstance(cfg[name], dict):
            LOGGER.warning("Configuration section '%s' is not an object; ignored", name)
            cfg.pop(name)
    LOGGER.info("Loaded configuration from %s", cfg_path)
    return cfg


def section(cfg: Dict[str, Any], name: str) -> Dict[str, Any]:
    """Return a deep copy of one configuration section (empty dict if absent)."""
    value = cfg.get(name, {})
    return copy.deepcopy(value) if isinstance(value, dict) else {}


def ensure_output_dirs() -> None:
    """Create the output directory tree described in the PRD."""
    for directory in (
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
