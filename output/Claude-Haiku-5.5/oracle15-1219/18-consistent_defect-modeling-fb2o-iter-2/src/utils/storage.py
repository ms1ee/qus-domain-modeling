"""Default data storage path management."""
import os

import numpy as np

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STORAGE_PATH = os.path.join(_SRC_DIR, "data", "matrix.csv")
STORAGE_DELIMITER = ","


class DataStorageManager:
    """Manages the default storage location and comma-separated matrix storage."""

    def __init__(self, defaultStoragePath=DEFAULT_STORAGE_PATH, storageDelimiter=STORAGE_DELIMITER):
        self.defaultStoragePath = defaultStoragePath
        self.storageDelimiter = storageDelimiter

    def resolve_path(self, path=None):
        """Return the given path, or the default storage path when none is given."""
        return path if path else self.defaultStoragePath

    def write_matrix(self, A, path=None):
        """Write a matrix as comma-separated values to the given or default path."""
        target = self.resolve_path(path)
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        A = np.atleast_2d(np.asarray(A, dtype=float))
        with open(target, "w", encoding="utf-8") as fh:
            for row in A:
                fh.write(self.storageDelimiter.join(repr(float(v)) for v in row) + "\n")
        return target
