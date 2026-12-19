"""Default data storage path management and comma-separated matrix storage."""

import os

import numpy as np


class DataStorageManager:
    """Manages the default data directory and saves matrices as CSV."""

    def __init__(self, default_storage_path=None, storage_format="csv"):
        if default_storage_path is None:
            default_storage_path = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "data")
            )
        self.default_storage_path = default_storage_path
        self.storage_format = storage_format

    def default_file_path(self, filename):
        """Return the full path of a file inside the default storage directory."""
        return os.path.join(self.default_storage_path, filename)

    def save_matrix(self, A, filename):
        """Save matrix A as comma-separated values and return the written path."""
        os.makedirs(self.default_storage_path, exist_ok=True)
        path = self.default_file_path(filename)
        A = np.atleast_2d(np.asarray(A, dtype=float))
        with open(path, "w", encoding="utf-8") as fh:
            for row in A:
                fh.write(",".join(repr(float(v)) for v in row) + "\n")
        return path
