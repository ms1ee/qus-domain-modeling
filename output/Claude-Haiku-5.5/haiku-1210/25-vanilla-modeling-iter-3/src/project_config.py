"""Model parameter configuration with JSON persistence."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Dict

DEFAULT_PARAMETERS: Dict[str, dict] = {
    "si": {"N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1, "days": 200, "dt": 0.1},
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0, "S0": None,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1, "exposed_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.2, "deltaH": 0.1, "alpha": 0.1,
        "S0": None, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
        "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.1, "gamma": 0.1, "v1": 0.2, "v2": 0.3333333333,
        "isolation_duration": 14, "days": 160, "dt": 1.0, "initial_infected": 10,
        "transmission_distance_threshold": 4.0, "seed": 42,
    },
    "data": {"population": 58500000, "contact_rate": 20.0},
}


def default_parameters() -> dict:
    """Return a deep copy of the PRD default parameters."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def write_parameters(path, parameters: dict = None) -> Path:
    """Write parameters to a JSON configuration file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = parameters if parameters is not None else default_parameters()
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def load_parameters(path) -> dict:
    """Load parameters from JSON, falling back to defaults for missing entries.

    Raises ValueError if the file exists but is not valid JSON or not an object.
    """
    parameters = default_parameters()
    file_path = Path(path)
    if not file_path.is_file():
        return parameters
    try:
        loaded = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {file_path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError(f"configuration file {file_path} must contain a JSON object")
    for section, values in loaded.items():
        if isinstance(values, dict) and isinstance(parameters.get(section), dict):
            parameters[section].update(values)
        else:
            parameters[section] = values
    return parameters
