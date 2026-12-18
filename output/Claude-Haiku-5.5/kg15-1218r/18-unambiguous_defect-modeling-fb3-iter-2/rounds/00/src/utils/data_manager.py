"""Data management: default data path and matrix loading."""

import os

from utils.matrixFromFile import load_array


_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJECT_DIR = os.path.dirname(_SRC_DIR)
DEFAULT_DATA_PATH = os.path.join(_PROJECT_DIR, "data", "matrix.txt")


class DataManager:
    """Manages the default data location and loads matrices from files."""

    def __init__(self, default_data_path=DEFAULT_DATA_PATH):
        self.defaultDataPath = default_data_path

    def resolve_path(self, path=None):
        """Return the given path, or the default data path when path is None/empty."""
        return path if path else self.defaultDataPath

    def load_matrix(self, model, path=None):
        """Load a matrix for the given model from path (or the default path)."""
        return load_array(self.resolve_path(path), model)
