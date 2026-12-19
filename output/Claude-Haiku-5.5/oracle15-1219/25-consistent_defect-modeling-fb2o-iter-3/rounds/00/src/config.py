"""Default parameters, file-system locations and configuration export.

Numerical defaults follow the PRD. Where the PRD leaves a value open, a
documented choice is made so that the models produce meaningful dynamics.
"""

import copy
import json
import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)
INPUT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
INPUT_EXCEL_PATH = os.path.join(INPUT_DATA_DIR, "epidemic_data.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
OUTPUT_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
CONFIG_JSON_PATH = os.path.join(CONFIG_DIR, "model_config.json")

# Population of Hubei Province used to convert cumulative counts into S/E/I/R.
HUBEI_POPULATION = 58_500_000
# Relative infectiousness of exposed (latent) individuals in the comparison study.
LATENT_INFECTIVITY_SCENARIO = 0.3
# Frame sampling interval (days) for spatial animation frames.
SPATIAL_FRAME_INTERVAL = 5

# SI model: PRD values (beta=0.01, r=10, N=10000, S0=9999, I0=1, 200 days).
SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

# SIR model: PRD values (beta=0.05, gamma=0.1, 100 days). R0 = beta/gamma.
SIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

# SEIR model: PRD values (beta=0.03, sigma=0.1, gamma=0.1, r=20, 160 days).
SEIR_DEFAULTS = {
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
    "dt": 1.0,
    "latent_infectivity": 0.0,
}

# Isolation SEIR model. PRD fixes q, deltaI, gammaI and the 70-day horizon.
# The remaining rates are chosen for a plausible outbreak in a 58.5M population.
ISOLATION_DEFAULTS = {
    "N": 58_500_000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": 58_499_900,
    "E0": 0,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

# Spatial Brownian-motion SEIR model. PRD: 50x50 grid, 2500 individuals,
# sigma=2, threshold 4 grid units, beta=0.04, v1=1/5, v2=1/3, 14-day isolation.
SPATIAL_DEFAULTS = {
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
    "initial_infected": 5,
    "transmission_distance_threshold": 4.0,
    "seed": 2024,
}


def default_configs() -> dict:
    """Return a deep copy of every default configuration as a dictionary."""
    return copy.deepcopy(
        {
            "SI": SI_DEFAULTS,
            "SIR": SIR_DEFAULTS,
            "SEIR": SEIR_DEFAULTS,
            "ISOLATION_SEIR": ISOLATION_DEFAULTS,
            "SPATIAL_BROWNIAN": SPATIAL_DEFAULTS,
            "real_data": {
                "input_excel": INPUT_EXCEL_PATH,
                "population": HUBEI_POPULATION,
            },
            "latent_infectivity_scenario": LATENT_INFECTIVITY_SCENARIO,
        }
    )


def save_default_configs(path: str = CONFIG_JSON_PATH) -> str:
    """Write the default configuration to a JSON file and return its path."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(default_configs(), handle, indent=4, ensure_ascii=False)
    return path
