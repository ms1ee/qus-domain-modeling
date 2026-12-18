"""Default data storage path management."""

import os

DEFAULT_DATA_DIRECTORY = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
)
DEFAULT_DATA_FILE = "matrix.txt"


class DataStorageManager:
    """Provides the default location of matrix data files."""

    def __init__(self, default_data_path=DEFAULT_DATA_DIRECTORY):
        self.default_data_path = os.path.normpath(default_data_path)

    def default_file_path(self, file_name=DEFAULT_DATA_FILE):
        return os.path.join(self.default_data_path, file_name)
