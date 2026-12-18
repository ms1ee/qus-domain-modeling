"""Project paths and default parameter presets taken from the PRD."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Input data
DATA_DIR = PROJECT_ROOT / "data"
EPIDEMIC_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

# Output tree (see PRD section 5.5)
OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
BACKUP_DIR = OUTPUT_DIR / "backup"
RAW_CSV_FILE = DATA_OUT_DIR / "raw_epidemic_data.csv"
MODEL_CONFIG_FILE = DATA_OUT_DIR / "model_config.json"

# Real-data preprocessing constants
HUBEI_POPULATION = 58_500_000
DEFAULT_INCUBATION_DAYS = 7
ESTIMATION_DT = 0.2

# PRD parameter presets
SI_PARAMS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999.0,
    "I0": 1.0,
    "days": 200,
    "dt": 1.0,
}

SIR_PARAMS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 100,
    "dt": 1.0,
}

SEIR_PARAMS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999.0,
    "E0": 0.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 160,
    "dt": 1.0,
    "includes_latent_infectiousness": False,
    "latent_infectivity": 0.5,
}

ISOLATION_SEIR_PARAMS = {
    "N": 1_000_000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "E0": 20.0,
    "I0": 10.0,
    "Sq0": 0.0,
    "Eq0": 0.0,
    "H0": 0.0,
    "R0": 0.0,
    "days": 70,
    "dt": 0.1,
}

SPATIAL_PARAMS = {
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
    "transmission_distance_threshold": 4.0,
    "seed": 2024,
    "frame_interval": 5,
}


def ensure_output_dirs() -> None:
    """Create every output directory used by the program."""
    for directory in (
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        DATA_OUT_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
        BACKUP_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
