"""Project paths and PRD default parameter sets.

All paths are resolved relative to the project root so that the program can be
started from any working directory.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"
BACKUP_DIR = OUTPUT_DIR / "backup"

CONFIG_DIR = PROJECT_ROOT / "config"
CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

HUBEI_POPULATION = 58_500_000
INCUBATION_WINDOW_DAYS = 5
EXPECTED_DATA_ROWS = 77
RANDOM_SEED = 2024

# Parameter sets taken from the PRD. Written to CONFIG_FILE on every run.
PRD_PARAMETERS = {
    "si": {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
    },
    "sir": {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
        "days": 100, "dt": 1.0,
    },
    "seir": {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectious": False,
    },
    "isolation_seir": {
        "N": 10000, "beta": 0.3, "sigma": 0.1, "gamma": 0.05, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.03,
        "alpha": 0.05, "S0": 9999, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    },
    "spatial": {
        "grid_size": 50, "num_individuals": 2500, "sigma": 2.0, "beta": 0.04,
        "transmission_distance": 4.0, "sigma_rate": 0.2, "gamma": 0.1,
        "v1": 0.2, "v2": 1.0 / 3.0, "isolation_duration": 14, "days": 200,
        "dt": 1.0, "initial_infected": 10, "seed": RANDOM_SEED,
    },
    "estimation": {
        "algorithm": "least_squares", "max_iterations": 200,
        "population": HUBEI_POPULATION, "incubation_days": INCUBATION_WINDOW_DAYS,
    },
}


def ensure_output_dirs() -> None:
    """Create every output and configuration directory if it does not exist."""
    for directory in (
        IMAGES_DIR, SPATIAL_FRAMES_DIR, PROCESSED_DATA_DIR, RESULTS_DIR,
        REPORTS_DIR, BACKUP_DIR, CONFIG_DIR, DATA_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
