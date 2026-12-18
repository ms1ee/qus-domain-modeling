"""Global configuration: directory layout, default model parameters and logging.

All paths are resolved relative to the project root (the parent directory of
src/), so the program can be started from any working directory.
"""

import logging
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Input locations
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EXCEL_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")

# Output locations (layout follows PRD section 5.5)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
BACKUP_DIR = os.path.join(PROJECT_ROOT, "backup")
MODEL_CONFIG_PATH = os.path.join(PROCESSED_DATA_DIR, "model_config.json")
RAW_CSV_PATH = os.path.join(PROCESSED_DATA_DIR, "raw_data.csv")

# Real-data settings
HUBEI_POPULATION = 58_500_000
LATENT_PERIOD_DAYS = 7

# PRD parameter sets
SI_PARAMS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}

SIR_PARAMS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}

SEIR_PARAMS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": False,
    "latent_infectivity": 0.5,
}

ISOLATION_SEIR_PARAMS = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.02,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

SPATIAL_PARAMS = {
    "grid_size": 50,
    "num_individuals": 2500,
    "sigma": 2.0,
    "beta": 0.04,
    "transmission_distance_threshold": 4.0,
    "sigma_rate": 0.2,
    "gamma": 0.1,
    "v1": 1 / 5,
    "v2": 1 / 3,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "seed": 42,
}

# Isolation strategies: name -> (exposed isolation rate v1, infectious isolation rate v2, duration in days)
ISOLATION_STRATEGIES = {
    "no_isolation": (0.0, 0.0, 14),
    "exposed_isolation_only": (1 / 5, 0.0, 14),
    "infectious_isolation_only": (0.0, 1 / 3, 14),
    "full_isolation": (1 / 5, 1 / 3, 14),
}


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for path in (
        IMAGES_DIR,
        SPATIAL_FRAMES_DIR,
        PROCESSED_DATA_DIR,
        RESULTS_DIR,
        REPORTS_DIR,
    ):
        os.makedirs(path, exist_ok=True)


def configure_logging(level=logging.INFO):
    """Configure a simple console logger for the whole program."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
