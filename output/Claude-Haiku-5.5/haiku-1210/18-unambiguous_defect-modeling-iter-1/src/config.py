"""Storage configuration: default data directory and input path resolution."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STORAGE_PATH = os.path.join(PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = "matrix.txt"


def resolve_input_path(path):
    """Return the path to read.

    If the given path exists as-is, it is used. Otherwise, a relative path is
    looked up inside the default storage directory. If neither exists, the
    original path is returned so that the reader reports a clear error.
    """
    if os.path.exists(path):
        return path
    if not os.path.isabs(path):
        candidate = os.path.join(DEFAULT_STORAGE_PATH, path)
        if os.path.exists(candidate):
            return candidate
    return path
