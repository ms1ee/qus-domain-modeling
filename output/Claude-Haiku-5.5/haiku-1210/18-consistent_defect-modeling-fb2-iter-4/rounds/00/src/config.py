"""Data storage configuration: default data path and storage format."""

import os


class DataStorageConfig:
    """Manages the default matrix data location and storage format."""

    DEFAULT_RELATIVE_PATH = os.path.join("data", "matrix.csv")

    def __init__(self, defaultDataPath=None, storageFormat="csv"):
        self.defaultDataPath = defaultDataPath if defaultDataPath is not None \
            else self.DEFAULT_RELATIVE_PATH
        self.storageFormat = storageFormat

    def get_default_path(self):
        """Return the default matrix data file path."""
        return self.defaultDataPath

    def set_default_path(self, path):
        """Override the default matrix data file path."""
        self.defaultDataPath = path
