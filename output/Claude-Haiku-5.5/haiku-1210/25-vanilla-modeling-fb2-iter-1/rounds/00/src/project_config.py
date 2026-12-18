"""Default parameter sets, data-processing settings and JSON configuration helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

# Population of Hubei Province used for the real-data analysis.
HUBEI_POPULATION = 58_500_000

# SI model: 200-day simulation (PRD 2.1).
DEFAULT_SI_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}

# SIR model: 100-day simulation, beta=0.05, gamma=0.1 (PRD 2.1).
DEFAULT_SIR_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}

# SEIR model: 160-day simulation (PRD 2.1). S0 = N - 1.
DEFAULT_SEIR_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "infectious_in_latent_period": False,
}

# Seven-state isolation SEIR model: 70-day simulation (PRD 2.3).
# Transition mapping used by IsolationSEIRModel:
#   S -> E (beta), S -> Sq (q), Sq -> S (lambda_val), E -> I (sigma),
#   E -> Eq (q), Eq -> E (lambda_val), Eq -> I (deltaH), I -> H (deltaI),
#   I -> R (gamma), H -> R (gammaI), R -> S (alpha).
DEFAULT_ISOLATION_CONFIG: Dict[str, Any] = {
    "N": 1000000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.05,
    "alpha": 0.0,
    "S0": 999999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

# Spatial Brownian model (PRD 2.4).
DEFAULT_SPATIAL_CONFIG: Dict[str, Any] = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance_threshold": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 5,
    "frame_interval": 10,
    "seed": 42,
}

DEFAULT_DATA_CONFIG: Dict[str, Any] = {
    "population": HUBEI_POPULATION,
    "latent_days": 5,
}

DEFAULT_ESTIMATION_CONFIG: Dict[str, Any] = {
    "method": "trf",
    "tolerance": 1e-8,
}

DEFAULT_SENSITIVITY_CONFIG: Dict[str, Any] = {
    "perturbation_percent": 10.0,
}


def build_default_configuration() -> Dict[str, Any]:
    """Return all default parameter sets as one JSON-serialisable dictionary."""
    return {
        "si_model": dict(DEFAULT_SI_CONFIG),
        "sir_model": dict(DEFAULT_SIR_CONFIG),
        "seir_model": dict(DEFAULT_SEIR_CONFIG),
        "isolation_seir_model": dict(DEFAULT_ISOLATION_CONFIG),
        "spatial_brownian_model": dict(DEFAULT_SPATIAL_CONFIG),
        "data_processing": dict(DEFAULT_DATA_CONFIG),
        "parameter_estimation": dict(DEFAULT_ESTIMATION_CONFIG),
        "sensitivity_analysis": dict(DEFAULT_SENSITIVITY_CONFIG),
    }


def load_json_config(path) -> Dict[str, Any]:
    """Load a JSON configuration file and return its top-level dictionary."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"configuration file not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {file_path} must contain a JSON object")
    return data


def save_json_config(data: Dict[str, Any], path) -> Path:
    """Write a dictionary to a JSON file, creating parent directories if needed."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    return file_path
