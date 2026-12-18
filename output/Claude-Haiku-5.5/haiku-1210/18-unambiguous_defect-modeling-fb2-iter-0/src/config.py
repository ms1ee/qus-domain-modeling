"""Data storage configuration: default data directory management."""

import os


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_PATH = os.path.join(PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = "matrix.txt"


class DataStorageConfig:
    """Locates matrix data files relative to a default data directory."""

    def __init__(self, defaultDataPath=None):
        self.defaultDataPath = defaultDataPath if defaultDataPath else DEFAULT_DATA_PATH

    def resolve(self, file_path):
        """Return the path to use for a matrix file.

        An absolute path, or a relative path that exists as given, is returned
        unchanged. Otherwise the path is interpreted relative to the default
        data directory.
        """
        if os.path.isabs(file_path) or os.path.exists(file_path):
            return file_path
        candidate = os.path.join(self.defaultDataPath, file_path)
        if os.path.exists(candidate):
            return candidate
        return file_path
