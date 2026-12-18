import os

import numpy as np


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class DataSource:
    def __init__(self, filePath, delimiter=","):
        self.filePath = filePath
        self.delimiter = delimiter


class DataManager:
    """Manages the default matrix data storage location."""

    DEFAULT_FILE_NAME = "matrix.csv"

    def __init__(self, defaultStoragePath=None):
        if defaultStoragePath is None:
            defaultStoragePath = os.path.join(PROJECT_ROOT, "data")
        self.defaultStoragePath = defaultStoragePath

    def get_default_source(self):
        """Return the DataSource for the default matrix file (comma-separated)."""
        return DataSource(os.path.join(self.defaultStoragePath, self.DEFAULT_FILE_NAME), ",")

    def resolve_input(self, input_path=None):
        """Return the given input path, or the default file path when none is given."""
        if input_path is None:
            return self.get_default_source().filePath
        return input_path

    def save_matrix(self, A, file_name=None):
        """Save matrix A as comma-separated values in the default storage path."""
        if file_name is None:
            file_name = self.DEFAULT_FILE_NAME
        os.makedirs(self.defaultStoragePath, exist_ok=True)
        path = os.path.join(self.defaultStoragePath, file_name)
        np.savetxt(path, np.atleast_2d(np.asarray(A, dtype=float)), delimiter=",", fmt="%.17g")
        return path
