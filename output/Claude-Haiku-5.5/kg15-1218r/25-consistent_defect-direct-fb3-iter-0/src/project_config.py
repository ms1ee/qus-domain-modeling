"""Project-wide paths, default model parameters and constants.

All paths are resolved relative to the project root (the parent of ``src``),
so the program can be launched from any working directory.
"""

from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent

# Input and configuration locations
DATA_DIR = PROJECT_ROOT / "data"
CONFIG_DIR = PROJECT_ROOT / "config"
RAW_EXCEL_PATH = DATA_DIR / "epidemic_data.xlsx"
RAW_CSV_PATH = DATA_DIR / "epidemic_raw_data.csv"
SYNTHETIC_CSV_PATH = DATA_DIR / "epidemic_data_synthetic.csv"
MODEL_CONFIG_PATH = CONFIG_DIR / "model_config.json"

# Output locations (see PRD section 5.5)
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
BACKUP_DIR = OUTPUT_DIR / "backup"

# Hubei Province population used to scale the COVID-19 data (approximate)
HUBEI_POPULATION = 58_500_000
RANDOM_SEED = 42

# Default parameters of every model. Stored as JSON in config/model_config.json.
DEFAULT_MODEL_CONFIG = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 0.1,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 0.1,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1, "epsilon": 0.0,
    },
    "isolation": {
        "N": 58000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1,
        "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
        "lambda_val": 0.05, "deltaH": 0.02, "alpha": 0.01,
        "S0": 57999900, "E0": 50, "I0": 50, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0,
        "beta": 0.04, "sigma_rate": 0.19, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14,
        "days": 120, "dt": 1.0, "initial_infected": 10,
        "transmission_distance": 4.0,
    },
}
