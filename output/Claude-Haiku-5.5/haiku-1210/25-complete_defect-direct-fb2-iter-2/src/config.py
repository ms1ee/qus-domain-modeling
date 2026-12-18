"""Project paths, default parameter sets (taken from the PRD) and configuration helpers."""

from __future__ import annotations

import json
import logging
from copy import deepcopy
from pathlib import Path

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
CONFIG_FILE = PROJECT_ROOT / "config" / "model_parameters.json"

# Hubei Province resident population used for scaling real-data compartments.
HUBEI_POPULATION = 58_500_000

DEFAULT_SI_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

DEFAULT_SIR_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

DEFAULT_SEIR_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}

# The PRD fixes q, deltaI and gammaI; the remaining values are project defaults.
DEFAULT_ISOLATION_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

DEFAULT_SPATIAL_CONFIG = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "kernel_scale": 2.0,
    "isolation_enabled": True,
    "seed": 42,
    "frame_interval": 2,
    "replicates": 2,
}

DEFAULT_ESTIMATION_CONFIG = {
    "population": HUBEI_POPULATION,
    "incubation_days": 5,
    "test_days": 14,
}

DEFAULT_SENSITIVITY_CONFIG = {"perturbation": 0.1}

DEFAULT_LATENT_CONFIG = {"factors": [0.0, 0.5, 1.0]}

SECTION_DEFAULTS = {
    "si": DEFAULT_SI_CONFIG,
    "sir": DEFAULT_SIR_CONFIG,
    "seir": DEFAULT_SEIR_CONFIG,
    "isolation_seir": DEFAULT_ISOLATION_CONFIG,
    "spatial": DEFAULT_SPATIAL_CONFIG,
    "estimation": DEFAULT_ESTIMATION_CONFIG,
    "sensitivity": DEFAULT_SENSITIVITY_CONFIG,
    "latent": DEFAULT_LATENT_CONFIG,
}


def merge_config(defaults: dict, overrides: dict | None = None) -> dict:
    """Return a deep copy of ``defaults`` updated with ``overrides``.

    Raises
    ------
    ValueError
        If ``overrides`` is neither ``None`` nor a mapping.
    """
    merged = deepcopy(defaults)
    if overrides is None:
        return merged
    if not isinstance(overrides, dict):
        raise ValueError("configuration must be a mapping of parameter names to values")
    merged.update(deepcopy(overrides))
    return merged


def load_config_file(path: str | Path = CONFIG_FILE) -> dict:
    """Load the JSON parameter file. A missing file yields an empty mapping.

    Raises
    ------
    ValueError
        If the file exists but cannot be parsed or has the wrong top-level type.
    """
    file_path = Path(path)
    if not file_path.exists():
        LOGGER.warning("configuration file %s not found; using built-in defaults", file_path)
        return {}
    try:
        with open(file_path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {file_path} must contain a JSON object")
    return data


def load_all_configs(path: str | Path = CONFIG_FILE) -> dict:
    """Return the merged parameter set for every section (file overrides defaults)."""
    overrides = load_config_file(path)
    return {
        section: merge_config(defaults, overrides.get(section))
        for section, defaults in SECTION_DEFAULTS.items()
    }


def ensure_output_dirs() -> None:
    """Create the output directory tree described in PRD section 5.5."""
    for directory in (
        OUTPUT_DIR,
        IMAGES_DIR,
        FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
