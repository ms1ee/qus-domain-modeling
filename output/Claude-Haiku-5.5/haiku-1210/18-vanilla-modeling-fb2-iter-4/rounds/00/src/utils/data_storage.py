"""Default data storage path management."""

import os

DEFAULT_DATA_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "data")
)
DEFAULT_DATA_FILE = "matrix.txt"


class DataStorageManager:
    def __init__(self, defaultDataPath=DEFAULT_DATA_DIR):
        self.defaultDataPath = defaultDataPath

    def default_file_path(self, filename=DEFAULT_DATA_FILE) -> str:
        return os.path.join(self.defaultDataPath, filename)

    def resolve_input_path(self, input_path=None) -> str:
        if input_path:
            return input_path
        return self.default_file_path()
