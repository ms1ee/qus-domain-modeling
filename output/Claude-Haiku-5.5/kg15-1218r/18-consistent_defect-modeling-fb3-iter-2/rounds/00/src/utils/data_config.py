"""Default data storage configuration."""

import os


_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DataStorageConfig:
    """Holds the default storage location and format for matrix data files."""

    def __init__(self, defaultStoragePath=None, fileFormat="csv"):
        if defaultStoragePath is None:
            defaultStoragePath = os.path.join(_PROJECT_ROOT, "data")
        self.defaultStoragePath = defaultStoragePath
        self.fileFormat = fileFormat

    def default_file_path(self) -> str:
        """Path of the default matrix data file (comma-separated values)."""
        return os.path.join(self.defaultStoragePath, "matrix." + self.fileFormat)
