"""Project paths and default model parameters taken from the PRD.

All model modules read their default parameters from this file so that the
PRD values live in one place.
"""

import os

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
BACKUP_DIR = os.path.join(OUTPUT_DIR, "backup")

EPIDEMIC_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
MODEL_CONFIG_PATH = os.path.join(CONFIG_DIR, "model_parameters.json")

# Hubei Province population used to convert cumulative counts into S, E, I, R.
HUBEI_POPULATION = 58_500_000
# Number of trailing days whose new cases are treated as the latent (exposed) pool.
LATENT_WINDOW_DAYS = 5
# Spatial frames are written every this many simulated days.
SPATIAL_FRAME_INTERVAL = 10

SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}

SIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}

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
    "dt": 0.1,
    "latent_infectious": False,
}

# Rates of the seven-state isolation model.
#   beta     : S -> E infection (beta * S * I / N)
#   sigma    : E -> I progression
#   q        : S -> Sq isolation of susceptibles
#   alpha    : Sq -> S release from isolation
#   lambda_val: E -> Eq isolation of exposed individuals
#   deltaI   : I -> H hospitalisation
#   gammaI   : I -> R recovery (PRD recovery rate)
#   gamma    : H -> R discharge from hospital
#   deltaH   : Eq -> I release of quarantined exposed individuals
ISOLATION_SEIR_DEFAULTS = {
    "N": 58_500_000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": 58_499_900,
    "E0": 0,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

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
    "initial_infected": 10,
    "transmission_distance_threshold": 4.0,
    "seed": 42,
}
