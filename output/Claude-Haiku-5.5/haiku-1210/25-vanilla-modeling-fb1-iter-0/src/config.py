"""Project paths, default configuration and JSON configuration persistence."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path

from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "model_config.json"


def get_default_config() -> dict:
    """Return the complete default configuration (sections per model and task)."""
    isolation = {k: v for k, v in ISOLATION_DEFAULTS.items() if not k.startswith("S0")}
    return {
        "si": copy.deepcopy(SI_DEFAULTS),
        "sir": copy.deepcopy(SIR_DEFAULTS),
        "seir": copy.deepcopy(SEIR_DEFAULTS),
        "isolation": isolation,
        "spatial": copy.deepcopy(SPATIAL_DEFAULTS),
        "data": {
            "raw_path": "data/epidemic_data.xlsx",
            "population": 58500000,
            "latency_days": 5,
        },
        "estimation": {
            "algorithm": "least_squares",
            "tolerance": 1e-8,
            "train_fraction": 0.8,
        },
        "sensitivity": {
            "perturbations": [-0.2, -0.1, 0.1, 0.2],
        },
        "latent_period": {
            "infectiousness_factor": 0.5,
        },
    }


def load_config(path=CONFIG_PATH) -> dict:
    """Load a JSON configuration, merging it over the defaults.

    Missing or malformed files fall back to the defaults with a warning.
    """
    cfg = get_default_config()
    target = Path(path)
    if not target.exists():
        return cfg
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read configuration %s (%s); using defaults", target, exc)
        return cfg
    if not isinstance(data, dict):
        logger.warning("configuration %s is not a JSON object; using defaults", target)
        return cfg
    for section, values in data.items():
        if isinstance(values, dict) and isinstance(cfg.get(section), dict):
            cfg[section].update(values)
        else:
            cfg[section] = values
    return cfg


def save_config(cfg: dict, path=CONFIG_PATH) -> Path:
    """Write the configuration as formatted JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return target
