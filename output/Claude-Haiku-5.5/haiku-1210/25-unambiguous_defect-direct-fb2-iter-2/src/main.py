"""Main entry point: runs all models, real-data analysis and evaluation.

Usage:
    python src/main.py [--config path/to/model_parameters.json]
"""

import argparse
import logging
import sys
from typing import Any, Dict, List, Optional

import numpy as np

from config import (CONFIG_FILE, FRAMES_DIR, IMAGES_DIR, OUTPUT_DATA_DIR,
                    OUTPUT_DIR, RAW_DATA_FILE, REPORTS_DIR, RESULTS_DIR, DATA_DIR,
                    load_config, save_config)
from data_processing import DataProcessor
from isolation_seir_placeholder import *  # noqa: F401,F403  (replaced below)
