"""Default configuration, JSON configuration handling and project paths."""

import copy
import json
from pathlib import Path

DEFAULT_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
        "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        "latent_infectiousness": 0.0,
    },
    "isolation": {
        "N": 10000, "beta": 0.3, "sigma": 0.1, "gamma": 0.1,
        "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
        "lambda_val": 0.05, "deltaH": 0.1, "alpha": 0.1,
        "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0, "H0": 0,
        "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.1, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 100, "dt": 1.0, "initial_infected": 5,
        "kernel_scale": 2.0, "seed": 42, "frame_interval": 10,
        "n_runs": 3,
    },
    "sensitivity": {
        "base": {
            "N": 10000, "beta": 0.3, "sigma": 0.1, "gamma": 0.1,
            "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
        },
        "parameters": ["beta", "sigma", "gamma"],
        "relative_changes": [0.8, 0.9, 1.0, 1.1, 1.2],
    },
    "latent": {"epsilons": [0.0, 0.5, 1.0]},
    "data": {"population": 58500000, "latent_days": 10},
}


def build_paths(base_dir=None):
    """Return a dictionary of project paths rooted at ``base_dir``."""
    if base_dir:
        base = Path(base_dir).resolve()
    else:
        base = Path(__file__).resolve().parent.parent
    output = base / "output"
    images = output / "images"
    return {
        "base": base,
        "raw_data": base / "data" / "epidemic_data.xlsx",
        "output": output,
        "images": images,
        "spatial_frames": images / "spatial_spread_frames",
        "data": output / "data",
        "results": output / "results",
        "reports": output / "reports",
    }


def ensure_output_dirs(paths):
    """Create every output directory referenced by ``paths``."""
    for key in ("output", "images", "spatial_frames", "data",
                "results", "reports"):
        paths[key].mkdir(parents=True, exist_ok=True)


def _deep_merge(base, override):
    """Recursively merge ``override`` into a copy of ``base``."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Raises OSError if the file is missing and ValueError if it is malformed.
    """
    if path is None:
        return copy.deepcopy(DEFAULT_CONFIG)
    path = Path(path)
    if not path.is_file():
        raise OSError(f"configuration file not found: {path}")
    try:
        with open(path, encoding="utf-8") as handle:
            user_cfg = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(user_cfg, dict):
        raise ValueError("configuration root must be a JSON object")
    return _deep_merge(DEFAULT_CONFIG, user_cfg)


def save_config(cfg, path):
    """Write the configuration dictionary to ``path`` as JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
