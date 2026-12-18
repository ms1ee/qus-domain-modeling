"""Project paths and JSON/CSV configuration helpers."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Union

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
EXCEL_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
DEFAULT_CONFIG_PATH = SRC_DIR / "config" / "model_params.json"


def ensure_output_dirs() -> None:
    """Create every input/output directory used by the program."""
    for directory in (DATA_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                      PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_json(path: Union[str, Path]) -> Dict[str, Any]:
    """Load a JSON file into a dictionary."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Union[str, Path], data: Dict[str, Any]) -> None:
    """Save a dictionary as an indented JSON file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def load_model_config(path: Union[str, Path] = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    """Load the model parameter configuration file."""
    return load_json(path)
