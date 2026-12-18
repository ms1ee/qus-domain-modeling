"""Default data storage path management."""

import os


_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_DATA_DIR = os.path.join(_SRC_DIR, "data")
DEFAULT_INPUT_FILE = "matrix.txt"


def get_default_data_dir():
    """Return the default directory where matrix data files are stored."""
    return DEFAULT_DATA_DIR


def get_default_input_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE)
