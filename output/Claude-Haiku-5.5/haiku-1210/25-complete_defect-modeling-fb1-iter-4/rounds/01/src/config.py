"""Project-wide paths, configuration file handling and shared constants.

All paths are resolved relative to the project root (the parent directory of
src/), so the program can be launched from any working directory.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Union

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent

# Input data
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

# Output tree (see PRD section 5.5)
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Configuration files written at runtime
CONFIG_DIR = PROJECT_ROOT / "config"

# Shared constants
HUBEI_POPULATION = 58_500_000
LATENT_DAYS = 5

# Isolation strategies for the spatial model (PRD 2.4)
ISOLATION_STRATEGIES: List[Dict[str, Any]] = [
    {
        "name": "no_isolation",
        "exposed_isolation_rate": 0.0,
        "infectious_isolation_rate": 0.0,
        "isolation_duration_days": 14,
    },
    {
        "name": "exposed_only",
        "exposed_isolation_rate": 1.0 / 5.0,
        "infectious_isolation_rate": 0.0,
        "isolation_duration_days": 14,
    },
    {
        "name": "infectious_only",
        "exposed_isolation_rate": 0.0,
        "infectious_isolation_rate": 1.0 / 3.0,
        "isolation_duration_days": 14,
    },
    {
        "name": "full_isolation",
        "exposed_isolation_rate": 1.0 / 5.0,
        "infectious_isolation_rate": 1.0 / 3.0,
        "isolation_duration_days": 14,
    },
]


@dataclass
class ModelParameters:
    """Key epidemic parameters as described by the PRD (domain model ModelParameters)."""

    population: int = 10000
    beta: float = 0.03
    gamma: float = 0.1
    sigma: float = 0.1
    contact_rate: float = 10.0
    isolation_rate: float = 0.000001
    hospitalization_rate: float = 0.13
    gamma_i: float = 0.007
    brownian_sigma: float = 2.0

    def to_dict(self) -> Dict[str, Any]:
        """Return the parameters as a plain dictionary."""
        return asdict(self)


def ensure_directories() -> None:
    """Create every input/output/configuration directory used by the program."""
    for directory in (
        DATA_DIR,
        OUTPUT_DIR,
        IMAGES_DIR,
        FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
        CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def load_json_config(path: Union[str, Path]) -> Dict[str, Any]:
    """Load a JSON configuration file.

    Raises:
        ValueError: if the file is missing, is not valid JSON, or does not
            contain a JSON object at the top level.
    """
    file_path = Path(path)
    try:
        with file_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise ValueError(f"configuration file not found: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file is not valid JSON: {file_path}: {exc}") from exc
    except OSError as exc:
        raise ValueError(f"cannot read configuration file {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    return data


def save_json_config(data: Dict[str, Any], path: Union[str, Path]) -> Path:
    """Write a dictionary to a JSON file (creating parent directories)."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with file_path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    except OSError as exc:
        raise ValueError(f"cannot write configuration file {file_path}: {exc}") from exc
    return file_path
