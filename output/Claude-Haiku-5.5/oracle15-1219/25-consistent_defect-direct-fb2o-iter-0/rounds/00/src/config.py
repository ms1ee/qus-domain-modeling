"""Project paths, default parameter sets and JSON configuration handling."""

import json
import logging
import os
from copy import deepcopy

from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS

logger = logging.getLogger(__name__)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EPIDEMIC_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")

CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
PARAMETER_FILE = os.path.join(CONFIG_DIR, "model_parameters.json")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
DATA_OUT_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")

# Hubei Province population used to convert cumulative counts into compartments.
HUBEI_POPULATION = 58_500_000
# Latent period (days) used by the exposed-compartment proxy for real data.
LATENT_PERIOD_DAYS = 5

_REQUIRED_DIRECTORIES = (
    DATA_DIR,
    CONFIG_DIR,
    OUTPUT_DIR,
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    DATA_OUT_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
)


def ensure_directories():
    """Create every input/output directory used by the program."""
    for directory in _REQUIRED_DIRECTORIES:
        os.makedirs(directory, exist_ok=True)


def default_parameters():
    """Return the PRD parameter sets for every model section."""
    return {
        "si": deepcopy(SI_DEFAULTS),
        "sir": deepcopy(SIR_DEFAULTS),
        "seir": deepcopy(SEIR_DEFAULTS),
        "isolation": deepcopy(ISOLATION_DEFAULTS),
        "spatial": deepcopy(SPATIAL_DEFAULTS),
    }


def save_parameters(params, path=PARAMETER_FILE):
    """Write the parameter dictionary to a JSON file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(params, handle, indent=2, ensure_ascii=False)


def load_parameters(path=PARAMETER_FILE):
    """Load parameters from JSON, falling back to PRD defaults.

    If the file does not exist it is created from the defaults. Unknown
    sections are ignored with a warning; unreadable files fall back to defaults.
    """
    params = default_parameters()
    if not os.path.isfile(path):
        save_parameters(params, path)
        return params
    try:
        with open(path, "r", encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read parameter file %s (%s); using defaults", path, exc)
        return params
    if not isinstance(stored, dict):
        logger.error("Parameter file %s must contain a JSON object; using defaults", path)
        return params
    for section, values in stored.items():
        if section in params and isinstance(values, dict):
            params[section].update(values)
        else:
            logger.warning("Ignoring unknown or malformed configuration section %r", section)
    return params
