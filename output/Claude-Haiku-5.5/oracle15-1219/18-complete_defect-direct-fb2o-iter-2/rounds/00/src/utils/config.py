"""Configuration and default data path management."""

import os

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# Default directory where matrix data files are stored.
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
# Default matrix data file used when --input is not given.
DEFAULT_INPUT_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")


def resolve_input_path(path=None):
    """Resolve the matrix file path.

    - None -> DEFAULT_INPUT_FILE
    - An existing path (absolute or relative to the current directory) is used as-is.
    - Otherwise, if the name exists inside DEFAULT_DATA_DIR, that file is used.
    - Otherwise the original path is returned so the caller reports it.
    """
    if path is None:
        return DEFAULT_INPUT_FILE
    if os.path.isabs(path) or os.path.exists(path):
        return path
    candidate = os.path.join(DEFAULT_DATA_DIR, path)
    if os.path.exists(candidate):
        return candidate
    return path
