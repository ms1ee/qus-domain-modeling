"""Project paths, default configuration values and JSON configuration helpers."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from data_processing import HUBEI_POPULATION
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_FILE = PROJECT_ROOT / "data" / "epidemic_data.xlsx"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"
DEFAULT_CONFIG_FILE = PROJECT_ROOT / "config" / "model_config.json"

LATENT_DAYS = 5
SENSITIVITY_PERTURBATION = 0.1


def get_default_configuration() -> Dict[str, Any]:
    """Return the complete default configuration as a JSON-serialisable dict."""
    return {
        "si": dict(SI_DEFAULTS),
        "sir": dict(SIR_DEFAULTS),
        "seir": dict(SEIR_DEFAULTS),
        "isolation_seir": dict(ISOLATION_DEFAULTS),
        "spatial": dict(SPATIAL_DEFAULTS),
        "data": {
            "population": HUBEI_POPULATION,
            "latent_days": LATENT_DAYS,
            "sensitivity_perturbation": SENSITIVITY_PERTURBATION,
        },
        "isolation_scenarios": {
            "no_isolation": {"q": 0.0, "alpha": 0.0, "lambda_val": 0.0, "deltaH": 0.0},
            "prd_isolation": {"q": 1e-6},
            "enhanced_isolation": {"q": 1e-5},
        },
    }


def save_configuration(path, config: Dict[str, Any]) -> Path:
    """Write a configuration dictionary to a JSON file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False, default=str)
    return target


def load_configuration(path) -> Dict[str, Any]:
    """Read a JSON configuration file; raises ValueError on malformed content."""
    source = Path(path)
    try:
        with source.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise ValueError(f"cannot read configuration file {source}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"malformed JSON in {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {source} must contain a JSON object")
    return data


def build_output_paths(root) -> Dict[str, Path]:
    """Create the output directory tree described in the PRD and return its paths."""
    base = Path(root)
    paths = {
        "root": base,
        "images": base / "images",
        "frames": base / "images" / "spatial_spread_frames",
        "data": base / "data",
        "results": base / "results",
        "reports": base / "reports",
        "config_file": DEFAULT_CONFIG_FILE,
    }
    for key in ("images", "frames", "data", "results", "reports"):
        paths[key].mkdir(parents=True, exist_ok=True)
    DEFAULT_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    return paths
