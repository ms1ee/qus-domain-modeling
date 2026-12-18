"""Default data storage path management."""
import os


_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(_SRC_DIR), "data")
DEFAULT_DATA_FILE_NAME = "matrix.txt"


def default_data_path():
    """Return the default matrix data file path."""
    return os.path.join(DEFAULT_DATA_DIR, DEFAULT_DATA_FILE_NAME)
