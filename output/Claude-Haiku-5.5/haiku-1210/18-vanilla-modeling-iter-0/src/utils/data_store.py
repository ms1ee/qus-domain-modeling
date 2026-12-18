"""Default data storage path management."""

import os


class DataStore:
    """Provides default paths for matrix data files."""

    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    DEFAULT_DATA_DIR = os.path.join(os.path.dirname(PROJECT_ROOT), "data")
    DEFAULT_FILE_NAME = "matrix.txt"

    def __init__(self, default_data_path=None):
        if default_data_path is None:
            default_data_path = os.path.join(self.DEFAULT_DATA_DIR, self.DEFAULT_FILE_NAME)
        self.default_data_path = default_data_path

    def get_default_path(self):
        """Return the default matrix data file path."""
        return self.default_data_path

    def resolve_path(self, input_path=None):
        """Return the given path, or the default path when none is given."""
        if input_path is None or input_path == "":
            return self.default_data_path
        return input_path
