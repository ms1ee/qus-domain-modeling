"""Default data storage path management and CSV persistence of matrices."""

import os

import numpy as np

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_PATH = os.path.join(_SRC_DIR, "data", "matrix.csv")


class DataStorageConfig:
    """Manages the default location of matrix data files."""

    def __init__(self, defaultDataPath=None):
        self.defaultDataPath = defaultDataPath or DEFAULT_DATA_PATH

    def resolve_input(self, path=None):
        """Return the given path, or the default data path when none is given."""
        return path if path else self.defaultDataPath

    def save_matrix(self, A, path=None):
        """Save a matrix as comma-separated values and return the file path."""
        target = self.resolve_input(path)
        A = np.atleast_2d(np.asarray(A, dtype=float))
        directory = os.path.dirname(os.path.abspath(target))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            for row in A:
                handle.write(",".join(repr(float(value)) for value in row) + "\n")
        return target
