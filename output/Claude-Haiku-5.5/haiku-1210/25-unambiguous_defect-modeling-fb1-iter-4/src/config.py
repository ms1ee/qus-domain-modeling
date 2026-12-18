"""Project configuration: paths, default model parameters, logging and file helpers."""

from __future__ import annotations

import copy
import json
import logging
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Union

PathLike = Union[str, Path]

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DATA_FILE: Path = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR: Path = PROJECT_ROOT / "config"
PARAMETER_FILE: Path = CONFIG_DIR / "model_parameters.json"
BACKUP_DIR: Path = PROJECT_ROOT / "backup"

OUTPUT_DIR: Path = PROJECT_ROOT / "output"
IMAGES_DIR: Path = OUTPUT_DIR / "images"
FRAMES_DIR: Path = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR: Path = OUTPUT_DIR / "data"
RESULTS_DIR: Path = OUTPUT_DIR / "results"
REPORTS_DIR: Path = OUTPUT_DIR / "reports"

# Approximate population of Hubei Province used for the real-data study.
HUBEI_POPULATION: int = 58_500_000
FIGURE_DPI: int = 120

DEFAULT_PARAMETERS: Dict[str, Any] = {
    "backup_enabled": True,
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 180, "dt": 0.1,
        "exposed_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 58500000, "beta": 0.35, "sigma": 0.2, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.1,
        "deltaH": 0.1, "alpha": 0.05, "S0": 58499900, "E0": 50, "I0": 50,
        "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333333333,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 5, "transmission_distance": 4.0, "seed": 42,
        "frame_interval": 10,
    },
    "estimation": {
        "method": "least_squares", "tolerance": 1e-8, "max_iterations": 200,
        "incubation_days": 7,
    },
    "sensitivity": {
        "parameters": ["beta", "gamma", "sigma", "r"],
        "variations": [-0.2, -0.1, 0.1, 0.2],
    },
}


def setup_logging(level: int = logging.INFO, log_file: Optional[PathLike] = None) -> None:
    """Configure the root logger for console (and optional file) output."""
    handlers = [logging.StreamHandler()]
    if log_file is not None:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def merge_dicts(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge override into a copy of base."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge_dicts(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def load_json(path: PathLike) -> Dict[str, Any]:
    """Load a JSON object from disk."""
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return data


def save_json(path: PathLike, data: Dict[str, Any]) -> Path:
    """Write a dictionary as indented JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return target


def load_parameters(path: PathLike = PARAMETER_FILE) -> Dict[str, Any]:
    """Load model parameters, creating the default configuration file if missing.

    Invalid files are reported and the defaults are used instead.
    """
    logger = logging.getLogger(__name__)
    defaults = copy.deepcopy(DEFAULT_PARAMETERS)
    target = Path(path)
    if not target.exists():
        save_json(target, defaults)
        logger.info("Default parameter file written to %s", target)
        return defaults
    try:
        user_values = load_json(target)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read %s (%s); using built-in defaults", target, exc)
        return defaults
    return merge_dicts(defaults, user_values)


def write_text_file(path: PathLike, content: str) -> Path:
    """Write text content (UTF-8), creating parent directories when needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def backup_directory(source: PathLike, backup_root: PathLike = BACKUP_DIR) -> Optional[Path]:
    """Copy a directory tree into a timestamped backup folder."""
    logger = logging.getLogger(__name__)
    src = Path(source)
    if not src.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destination = Path(backup_root) / stamp / src.name
    try:
        shutil.copytree(src, destination, dirs_exist_ok=True)
    except OSError as exc:
        logger.warning("Backup of %s failed: %s", src, exc)
        return None
    logger.info("Backup of %s written to %s", src, destination)
    return destination


@dataclass
class Project:
    """Project metadata and directory management."""

    name: str = "Markov Chain Infectious Disease Modelling"
    version: str = "1.0.0"
    output_directory: Path = OUTPUT_DIR
    backup_enabled: bool = True

    def prepare(self) -> None:
        """Create all input and output directories used by the program."""
        directories = (
            DATA_DIR, CONFIG_DIR, self.output_directory, IMAGES_DIR,
            FRAMES_DIR, PROCESSED_DIR, RESULTS_DIR, REPORTS_DIR,
        )
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
