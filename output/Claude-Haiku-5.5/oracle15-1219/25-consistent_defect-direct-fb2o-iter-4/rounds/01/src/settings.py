"""Project-wide paths, constants and small I/O helpers."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Iterable

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
RAW_CSV_FILE = DATA_OUT_DIR / "raw_data.csv"
CONFIG_JSON_FILE = DATA_OUT_DIR / "model_config.json"

# Hubei Province population used to scale the real-data compartments.
HUBEI_POPULATION = 58_500_000
# Length (days) of the window used to approximate the exposed compartment.
LATENT_WINDOW_DAYS = 5


def get_logger(name: str = "epidemic") -> logging.Logger:
    """Return a module logger."""
    return logging.getLogger(name)


def setup_logging(level: int = logging.INFO) -> None:
    """Configure root logging once for the whole program."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def ensure_output_dirs() -> None:
    """Create every output and data directory if it does not exist."""
    for directory in (DATA_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                      DATA_OUT_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


class _NumpyEncoder(json.JSONEncoder):
    """JSON encoder that understands numpy scalars and arrays."""

    def default(self, obj: Any) -> Any:  # noqa: D401 - json API
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return super().default(obj)


def save_json(data: Any, path: Path) -> None:
    """Write ``data`` as pretty-printed JSON, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, cls=_NumpyEncoder, ensure_ascii=False)


def write_text_file(path: Path, lines: Iterable[str]) -> None:
    """Write text lines to ``path`` (UTF-8), creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
