"""Default data storage path management and matrix saving."""

import os

import numpy as np

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STORAGE_PATH = os.path.join(_SRC_DIR, "data")


class DataManager:
    """Provides the default storage directory for matrix data files."""

    def __init__(self, default_storage_path=DEFAULT_STORAGE_PATH):
        self.default_storage_path = default_storage_path

    def default_file(self, file_name="matrix.txt"):
        """Return the default path of a matrix data file."""
        return os.path.join(self.default_storage_path, file_name)

    def save_array(self, path, A):
        """Save A as a comma-separated values file at `path`."""
        M = np.atleast_2d(np.asarray(A, dtype=float))
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            for row in M:
                handle.write(",".join(repr(float(v)) for v in row) + "\n")
        return path
