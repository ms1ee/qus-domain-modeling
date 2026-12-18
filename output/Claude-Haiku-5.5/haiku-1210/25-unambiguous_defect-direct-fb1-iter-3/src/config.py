"""Project configuration: directory layout and default parameters.

The defaults mirror the Product Requirements Document (PRD). Every module that
accepts a configuration dictionary merges the supplied values over these
defaults, so partial configurations are valid.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"
BACKUP_DIR = DATA_DIR / "backup"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGE_DIR = OUTPUT_DIR / "images"
FRAME_DIR = IMAGE_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORT_DIR = OUTPUT_DIR / "reports"

CONFIG_DIR = PROJECT_ROOT / "config"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "default_config.json"

# Hubei Province population used to scale the COVID-19 data (approximate).
HUBEI_POPULATION = 58_500_000
EXPECTED_RAW_ROWS = 77
EXPECTED_RAW_COLUMNS = 10

DEFAULT_CONFIG = {
    "si": {
        "N": 10000,
        "beta": 0.01,
        "r": 10,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
    },
    "sir": {
        # R0 here is the initial number of recovered individuals.
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    },
    "seir": {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 180,
        "dt": 0.1,
        "latent_infectivity": 0.0,
    },
    "isolation_seir": {
        "N": 10000,
        "beta": 0.3,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 0.000001,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.1,
        "E0": 0,
        "I0": 10,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 0.1,
    },
    "spatial": {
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
        "transmission_distance": 4.0,
        "frame_interval": 5,
        "seed": 42,
    },
    "estimation": {
        "population": HUBEI_POPULATION,
        "latent_days": 5,
        "dt": 0.1,
    },
    "latent_comparison": {
        "infectivity_values": [0.0, 0.5, 1.0],
    },
    "sensitivity": {
        "factors": [0.8, 0.9, 1.0, 1.1, 1.2],
        "parameters": ["beta", "sigma", "gamma", "r"],
    },
}
