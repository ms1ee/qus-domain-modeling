"""Main entry point: runs the classic models, the real-data pipeline, the isolation
model, the spatial simulation and the model analyses, then writes all outputs.

Usage:  python src/main.py [--config path/to/parameters.json]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402

from config import (  # noqa: E402
    IMAGES_DIR,
    FRAMES_DIR,
    PARAMETER_FILE,
    PROCESSED_DATA_DIR,
    RAW_DATA_FILE,
    REPORTS_DIR,
    RESULTS_DIR,
    ensure_output_dirs,
    load_parameters,
    save_parameters,
)
from data_processing import DataProcessor  # noqa: E402
from model_evaluation import (  # noqa: E402
    evaluate_models,
    latent_period_comparison,
    sensitivity_analysis,
    write_latent_period_comparison,
    write_model_comparison,
    write_sensitivity_csv,
    write_sensitivity_summary,
)
from models.isolation.isolation_seir_placeholder import *  # noqa: E402,F401,F403
