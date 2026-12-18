"""Default data storage path management."""

import os


SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(SRC_DIR, "data")
DEFAULT_INPUT_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")
DEFAULT_MODEL = "LU"


def default_input_path():
    """Return the default matrix data file path."""
    return DEFAULT_INPUT_FILE
