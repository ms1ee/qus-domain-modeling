"""Project configuration: filesystem layout, default model parameters and
JSON configuration helpers.

All paths are resolved relative to the project root so the program can be
started from any working directory.
"""

import copy
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_JSON_PATH = CONFIG_DIR / "model_parameters.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000
EXPECTED_DATA_ROWS = 77
RAW_COLUMNS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)

DEFAULT_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "S0": 9999,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
        "alpha": 0.02, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "sigma_rate": 0.2, "gamma": 0.1, "v1": 0.2, "v2": 1.0 / 3.0,
        "isolation_duration": 14, "days": 100, "dt": 1.0,
        "initial_infected": 10, "kernel_scale": 1.0,
    },
    "data": {
        "population": HUBEI_POPULATION,
        "incubation_days": 5,
        "fit_method": "trf",
        "fit_max_iterations": 500,
        "fit_tolerance": 1e-8,
    },
    "evaluation": {
        "perturbation_percent": 10.0,
    },
    "output": {
        "frame_interval": 5,
    },
}


def get_default_parameters():
    """Return a deep copy of the default parameter set."""
    return copy.deepcopy(DEFAULT_PARAMETERS)


def load_json_config(path):
    """Read a JSON configuration file and return its dictionary content."""
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    return data


def save_json_config(path, data):
    """Write a dictionary to a JSON configuration file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
    except OSError as exc:
        raise ValueError(f"cannot write configuration file {path}: {exc}") from exc
    return str(path)


def load_parameters(path=None):
    """Load parameters, falling back to defaults section by section.

    Parameters
    ----------
    path : str or Path or None
        Optional JSON file. ``None`` returns the built-in defaults.
    """
    defaults = get_default_parameters()
    if path is None:
        return defaults
    loaded = load_json_config(path)
    merged = dict(defaults)
    for section, values in loaded.items():
        if not isinstance(values, dict):
            raise ValueError(f"configuration section {section!r} must be an object")
        merged[section] = {**defaults.get(section, {}), **values}
    return merged


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (
        OUTPUT_DIR, IMAGES_DIR, FRAMES_DIR, PROCESSED_DIR,
        RESULTS_DIR, REPORTS_DIR, DATA_DIR, CONFIG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def write_text_lines(path, lines):
    """Write a list of strings, one per line, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        raise ValueError(f"cannot write file {path}: {exc}") from exc
    return str(path)
