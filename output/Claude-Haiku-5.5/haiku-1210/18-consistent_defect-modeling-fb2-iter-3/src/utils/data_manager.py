"""Data management: default storage path and comma-separated matrix persistence."""
import os

import numpy as np

from utils.matrixFromFile import load_array


_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STORAGE_PATH = os.path.join(os.path.dirname(_PROJECT_ROOT), "data")


class DataManager:
    """Manages the default matrix storage location."""

    def __init__(self, defaultStoragePath=DEFAULT_STORAGE_PATH):
        self.defaultStoragePath = defaultStoragePath

    def resolve_path(self, filename):
        """Return filename as-is if it exists, otherwise place it under the default storage path."""
        if os.path.isabs(filename) or os.path.exists(filename):
            return filename
        return os.path.join(self.defaultStoragePath, filename)

    def save_matrix(self, A, filename):
        """Save matrix A as comma-separated values under the default storage path."""
        A = np.atleast_2d(np.asarray(A, dtype=float))
        path = self.resolve_path(filename)
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            for row in A:
                handle.write(",".join(repr(float(v)) for v in row) + "\n")
        return path

    def load_matrix(self, filename, model):
        """Load a matrix from the default storage path (or an explicit path)."""
        return load_array(self.resolve_path(filename), model)
