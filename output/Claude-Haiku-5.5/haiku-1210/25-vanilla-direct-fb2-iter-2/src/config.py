"""Project configuration: default model parameters, input data locations and output paths."""
import os

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# ---------------------------------------------------------------------------
# Input / configuration locations
# ---------------------------------------------------------------------------
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DATA_PATH = os.path.join(DATA_DIR, "epidemic_data.xlsx")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
PARAMETER_JSON_PATH = os.path.join(CONFIG_DIR, "model_parameters.json")

# ---------------------------------------------------------------------------
# Output locations (PRD section 5.5)
# ---------------------------------------------------------------------------
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGE_DIR = os.path.join(OUTPUT_DIR, "images")
FRAME_DIR = os.path.join(IMAGE_DIR, "spatial_spread_frames")
PROCESSED_DIR = os.path.join(OUTPUT_DIR, "data")
RESULT_DIR = os.path.join(OUTPUT_DIR, "results")
REPORT_DIR = os.path.join(OUTPUT_DIR, "reports")

SI_FIGURE = os.path.join(IMAGE_DIR, "SI_model_result.png")
SIR_FIGURE = os.path.join(IMAGE_DIR, "SIR_model_result.png")
SEIR_FIGURE = os.path.join(IMAGE_DIR, "SEIR_model_result.png")
ISOLATION_FIGURE = os.path.join(IMAGE_DIR, "isolation_comparison.png")
SPATIAL_TIMESERIES_FIGURE = os.path.join(IMAGE_DIR, "spatial_brownian_timeseries.png")
SEIR_SUMMARY_PATH = os.path.join(PROCESSED_DIR, "seir_summary.txt")
PARAMETER_ESTIMATION_PATH = os.path.join(RESULT_DIR, "parameter_estimation.txt")
SENSITIVITY_CSV_PATH = os.path.join(RESULT_DIR, "sensitivity_analysis.csv")
SENSITIVITY_SUMMARY_PATH = os.path.join(RESULT_DIR, "sensitivity_analysis_summary.txt")
MODEL_COMPARISON_PATH = os.path.join(RESULT_DIR, "model_comparison.txt")
LATENT_COMPARISON_PATH = os.path.join(RESULT_DIR, "latent_period_comparison.txt")
ANALYSIS_SUMMARY_PATH = os.path.join(REPORT_DIR, "analysis_summary.txt")

# ---------------------------------------------------------------------------
# Real-data settings
# ---------------------------------------------------------------------------
HUBEI_POPULATION = 58500000
LATENT_DAYS = 5          # window (days) used to approximate exposed individuals
FRAME_INTERVAL = 5       # days between spatial animation frames

# ---------------------------------------------------------------------------
# Default model parameters
# ---------------------------------------------------------------------------
SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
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
    "R0": 0,          # initial recovered count
    "days": 100,
    "dt": 0.1,
}

SEIR_DEFAULTS = {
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
    "latent_infectivity": 0.0,   # transmission factor of exposed individuals
}

ISOLATION_DEFAULTS = {
    "N": 58500000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.02,
    "alpha": 0.01,
    "S0": 58499800,
    "E0": 100,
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
    "transmission_distance": 4.0,
    "sigma_rate": 0.1,
    "gamma": 0.1,
    "v1": 1.0 / 5.0,
    "v2": 1.0 / 3.0,
    "isolation_duration": 14,
    "days": 100,
    "dt": 1.0,
    "initial_infected": 10,
    "isolation_enabled": True,
    "seed": 42,
}
