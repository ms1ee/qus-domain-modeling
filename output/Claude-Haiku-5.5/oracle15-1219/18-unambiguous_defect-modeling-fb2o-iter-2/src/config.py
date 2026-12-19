"""Configuration for the Matrix Decomposition Toolkit."""

import os

# Project root is the parent directory of src/.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Default storage location for matrix data files.
DEFAULT_DATA_PATH = os.path.join(PROJECT_ROOT, "data", "matrix.txt")

# Supported decomposition algorithm codes.
SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

# Number of decimal places used when printing matrices.
DECIMAL_PRECISION = 6
