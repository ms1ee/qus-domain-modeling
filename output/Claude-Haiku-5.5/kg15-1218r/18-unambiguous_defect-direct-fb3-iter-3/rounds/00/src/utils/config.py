"""Default data storage path management."""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


def default_input_path():
    """Return the default matrix data file path."""
    return DEFAULT_INPUT_FILE
