"""Project settings: filesystem layout, default model parameters and JSON configuration I/O."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Dict, Union

SRC_DIR: Path = Path(__file__).resolve().parent
PROJECT_ROOT: Path = SRC_DIR.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DATA_FILE: Path = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR: Path = PROJECT_ROOT / "output"
IMAGES_DIR: Path = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR: Path = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR: Path = OUTPUT_DIR / "data"
RESULTS_DIR: Path = OUTPUT_DIR / "results"
REPORTS_DIR: Path = OUTPUT_DIR / "reports"
DEFAULT_SEED: int = 42

DEFAULT_CONFIG: Dict[str, Dict[str, Any]] = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.005,
        "alpha": 0.01, "S0": 9980, "E0": 10, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 1.0 / 5.0, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10,
    },
    "estimation": {
        "population": 58500000, "incubation_days": 5, "train_fraction": 0.8,
    },
    "evaluation": {
        "sensitivity_perturbations": [-0.2, -0.1, 0.1, 0.2],
        "latent_infectious_factors": [0.0, 0.25, 0.5, 1.0],
        "isolation_seeds": [1, 2, 3],
    },
}

logger = logging.getLogger(__name__)


def get_default_config() -> Dict[str, Dict[str, Any]]:
    """Return a deep copy of the default configuration."""
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path: Union[str, Path]) -> Dict[str, Dict[str, Any]]:
    """Load a JSON configuration file and merge it over the defaults.

    Sections present in the file update the default section key by key.

    Raises:
        ValueError: if the file cannot be read, is not valid JSON, or is not
            a JSON object.
    """
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot read configuration file {file_path}: {exc}") from exc
    try:
        user_cfg = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file {file_path} is not valid JSON: {exc}") from exc
    if not isinstance(user_cfg, dict):
        raise ValueError("configuration file must contain a JSON object")

    cfg = get_default_config()
    for section, values in user_cfg.items():
        if isinstance(values, dict) and isinstance(cfg.get(section), dict):
            cfg[section].update(values)
        else:
            cfg[section] = values
    return cfg


def save_config(cfg: Dict[str, Any], path: Union[str, Path]) -> Path:
    """Write a configuration dictionary as indented JSON and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except (OSError, TypeError) as exc:
        raise ValueError(f"cannot save configuration to {target}: {exc}") from exc
    return target


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in (IMAGES_DIR, SPATIAL_FRAMES_DIR, DATA_OUT_DIR,
                      RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def setup_logging(level: int = logging.INFO) -> None:
    """Configure console logging for the whole program."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
