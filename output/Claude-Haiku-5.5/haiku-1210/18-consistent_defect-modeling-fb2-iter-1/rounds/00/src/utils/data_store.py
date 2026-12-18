"""Default data storage path management."""

import os

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_STORAGE_PATH = os.path.normpath(os.path.join(_SRC_DIR, "..", "data"))
DEFAULT_INPUT_FILE = "matrix.txt"


class DataStore:
    """Manages the default directory where matrix data files are stored."""

    def __init__(self, default_storage_path=DEFAULT_STORAGE_PATH):
        self.defaultStoragePath = default_storage_path

    def default_input_path(self):
        """Return the default matrix data file path."""
        return os.path.join(self.defaultStoragePath, DEFAULT_INPUT_FILE)

    def resolve(self, file_name):
        """Resolve a file name against the default storage path if relative."""
        if os.path.isabs(file_name) or os.path.exists(file_name):
            return file_name
        candidate = os.path.join(self.defaultStoragePath, file_name)
        return candidate if os.path.exists(candidate) else file_name
