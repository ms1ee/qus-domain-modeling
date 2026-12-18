"""Project-wide paths, default model parameters and JSON configuration I/O."""

from __future__ import annotations

import copy
import json
import logging
from numbers import Real
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional, Union

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_config.json"
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

# Hubei Province population used for the real-data study.
HUBEI_POPULATION = 58_500_000

# ---------------------------------------------------------------------------
# Default model parameters (PRD values)
# ---------------------------------------------------------------------------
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
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": HUBEI_POPULATION, "beta": 0.5, "sigma": 0.2, "gamma": 0.1,
        "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05,
        "deltaH": 0.05, "alpha": 0.1,
        "S0": HUBEI_POPULATION - 10, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 1.0 / 5.0, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 120, "dt": 1.0, "initial_infected": 10, "seed": 42,
    },
    "data": {
        "latent_days": 5,
        "population": HUBEI_POPULATION,
    },
    "estimation": {
        "sensitivity_perturbation": 0.1,
        "latent_infectious_factor": 0.5,
    },
}


def _is_number(value: Any) -> bool:
    """Return True for real, non-boolean numbers (including numpy scalars)."""
    return isinstance(value, Real) and not isinstance(value, bool)


def get_default_config(section: str) -> Dict[str, Any]:
    """Return a deep copy of the default parameters of one model section."""
    if section not in DEFAULT_CONFIG:
        raise KeyError(f"unknown configuration section: {section!r}")
    return copy.deepcopy(DEFAULT_CONFIG[section])


def resolve_config(
    section: str,
    overrides: Optional[Mapping[str, Any]] = None,
    derive_s0_from: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Merge user overrides into the defaults of ``section``.

    If ``derive_s0_from`` is given and the user did not supply ``S0``, the
    susceptible count is derived as ``N - sum(derive_s0_from)`` so that the
    initial conditions automatically sum to the population.
    """
    params = get_default_config(section)
    user = dict(overrides) if overrides else {}
    params.update(user)
    if derive_s0_from is not None and "S0" not in user:
        population = params.get("N")
        others = [params.get(key) for key in derive_s0_from]
        if _is_number(population) and all(_is_number(v) for v in others):
            params["S0"] = population - sum(others)
    return params


def load_config(path: Union[str, Path] = CONFIG_FILE) -> Dict[str, Dict[str, Any]]:
    """Load the JSON configuration file, falling back to defaults on any problem."""
    config = copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    if not path.is_file():
        logger.info("configuration file %s not found; using built-in defaults", path)
        return config
    try:
        with path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read configuration file %s: %s", path, exc)
        return config
    if not isinstance(loaded, dict):
        logger.error("configuration file %s must contain a JSON object", path)
        return config
    for section, values in loaded.items():
        if section in config and isinstance(values, dict):
            config[section].update(values)
        else:
            logger.warning("ignoring unknown or malformed configuration section %r", section)
    return config


def save_config(config: Optional[Mapping[str, Any]] = None,
                path: Union[str, Path] = CONFIG_FILE) -> Path:
    """Write configuration (defaults when None) to a JSON file."""
    data = copy.deepcopy(config) if config is not None else copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    return path


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in (DATA_DIR, CONFIG_DIR, IMAGES_DIR, SPATIAL_FRAMES_DIR,
                      PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
