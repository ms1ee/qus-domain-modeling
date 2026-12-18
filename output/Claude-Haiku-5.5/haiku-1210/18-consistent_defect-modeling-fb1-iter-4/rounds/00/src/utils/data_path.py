"""Default data storage path management."""

import os

import numpy as np

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DEFAULT_STORAGE_PATH = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_INPUT_NAME = "matrix.csv"


class DataPathManager:
    """Resolves matrix data file locations against the default storage directory."""

    def __init__(self, default_storage_path: str = DEFAULT_STORAGE_PATH):
        self.default_storage_path = os.path.abspath(default_storage_path)

    def default_input_path(self) -> str:
        return os.path.join(self.default_storage_path, DEFAULT_INPUT_NAME)

    def resolve(self, path: str) -> str:
        """Return an existing file path if found; otherwise return the path unchanged.

        A bare file name that is not found in the current directory is looked up
        in the default storage directory.
        """
        if os.path.isfile(path):
            return os.path.abspath(path)
        if not os.path.isabs(path) and not os.path.dirname(path):
            candidate = os.path.join(self.default_storage_path, path)
            if os.path.isfile(candidate):
                return candidate
        return path

    def save_matrix(self, A, filename: str, fmt: str = "%.10g") -> str:
        """Store a matrix as comma-separated values; return the written path."""
        if os.path.dirname(filename):
            path = filename
        else:
            os.makedirs(self.default_storage_path, exist_ok=True)
            path = os.path.join(self.default_storage_path, filename)
        np.savetxt(path, np.atleast_2d(np.asarray(A, dtype=float)), delimiter=",", fmt=fmt)
        return path
