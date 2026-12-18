"""Project-wide paths and PRD parameter presets.

All output locations follow the "Output File Structure" section of the PRD.
Parameter presets are plain dictionaries so they can be serialised to JSON.
"""
from __future__ import annotations

import copy
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
EPIDEMIC_DATA_FILE = DATA_DIR / "epidemic_data.xlsx"
CONFIG_DIR = PROJECT_ROOT / "config"
MODEL_CONFIG_FILE = CONFIG_DIR / "model_parameters.json"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
SPATIAL_FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
DATA_OUT_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

ALL_OUTPUT_DIRECTORIES = [
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    DATA_OUT_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
    CONFIG_DIR,
]

# ---------------------------------------------------------------------------
# Population used to scale the Hubei Province data (approximate census value)
# ---------------------------------------------------------------------------
HUBEI_POPULATION = 58_500_000

# ---------------------------------------------------------------------------
# Model presets (PRD Section 2)
# ---------------------------------------------------------------------------
SI_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}

SIR_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

SEIR_CONFIG = {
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
    "dt": 1.0,
}

# Seven-state isolation SEIR model. Values not given in the PRD are chosen
# to produce a plausible epidemic on a population of 10,000.
ISOLATION_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.01,
    "S0": 9980,
    "E0": 10,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

# "Before isolation" scenario: no susceptible/exposed isolation.
ISOLATION_BASELINE_CONFIG = {
    **ISOLATION_CONFIG,
    "q": 0.0,
    "lambda_val": 0.0,
    "alpha": 0.0,
}

# Brownian motion spatial model (PRD Section 2.4)
SPATIAL_CONFIG = {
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
    "isolation_enabled": True,
    "days": 160,
    "dt": 1.0,
    "initial_infected": 10,
    "frame_interval": 10,
    "seed": 2020,
}

# Latent-period infectiousness factors (0 = E not infectious)
LATENT_INFECTIOUSNESS_VALUES = [0.0, 0.5, 1.0]

# Sensitivity analysis multiplicative factors
SENSITIVITY_FACTORS = [0.8, 0.9, 1.0, 1.1, 1.2]

# File names
SI_FIGURE = IMAGES_DIR / "SI_model_result.png"
SIR_FIGURE = IMAGES_DIR / "SIR_model_result.png"
SEIR_FIGURE = IMAGES_DIR / "SEIR_model_result.png"
ISOLATION_FIGURE = IMAGES_DIR / "isolation_comparison.png"
SPATIAL_TIMESERIES_FIGURE = IMAGES_DIR / "spatial_brownian_timeseries.png"
RAW_CSV_FILE = DATA_OUT_DIR / "raw_epidemic_data.csv"
SEIR_SUMMARY_FILE = DATA_OUT_DIR / "seir_summary.txt"
PARAMETER_ESTIMATION_FILE = RESULTS_DIR / "parameter_estimation.txt"
SENSITIVITY_CSV_FILE = RESULTS_DIR / "sensitivity_analysis.csv"
SENSITIVITY_SUMMARY_FILE = RESULTS_DIR / "sensitivity_analysis_summary.txt"
MODEL_COMPARISON_FILE = RESULTS_DIR / "model_comparison.txt"
LATENT_PERIOD_FILE = RESULTS_DIR / "latent_period_comparison.txt"
ANALYSIS_SUMMARY_FILE = REPORTS_DIR / "analysis_summary.txt"


def get_all_presets() -> dict:
    """Return a deep copy of every model preset, suitable for JSON export."""
    return copy.deepcopy(
        {
            "population": {"hubei_population": HUBEI_POPULATION},
            "si": SI_CONFIG,
            "sir": SIR_CONFIG,
            "seir": SEIR_CONFIG,
            "isolation": ISOLATION_CONFIG,
            "isolation_baseline": ISOLATION_BASELINE_CONFIG,
            "spatial": SPATIAL_CONFIG,
            "latent_infectiousness_values": LATENT_INFECTIOUSNESS_VALUES,
            "sensitivity_factors": SENSITIVITY_FACTORS,
        }
    )
