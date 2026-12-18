"""Default data storage path management. Matrix data files are stored as CSV."""

import os

import numpy as np


DEFAULT_STORAGE_PATH = "data"
DEFAULT_STORAGE_FORMAT = "csv"


class DataStorageConfig:
    def __init__(self, defaultStoragePath=DEFAULT_STORAGE_PATH,
                 storageFormat=DEFAULT_STORAGE_FORMAT):
        self.defaultStoragePath = defaultStoragePath
        self.storageFormat = storageFormat

    def resolve(self, filename):
        """Return the full path of `filename` inside the default storage directory."""
        return os.path.join(self.defaultStoragePath, filename)

    def save_matrix(self, A, filename):
        """Save matrix A as comma-separated values in the default storage directory."""
        os.makedirs(self.defaultStoragePath, exist_ok=True)
        path = self.resolve(filename)
        np.savetxt(path, np.atleast_2d(np.asarray(A, dtype=float)), delimiter=",")
        return path
