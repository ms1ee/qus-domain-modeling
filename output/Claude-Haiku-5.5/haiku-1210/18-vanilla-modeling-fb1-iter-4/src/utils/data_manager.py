"""Data management: default storage path and matrix loading."""

import os

from utils.matrixFromFile import load_array

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DEFAULT_STORAGE_PATH = os.path.join(_PROJECT_ROOT, "data", "matrix.txt")


class DataManager:
    """Manages the default data storage location and matrix loading."""

    def __init__(self, default_storage_path=DEFAULT_STORAGE_PATH):
        self.default_storage_path = default_storage_path

    def resolve_path(self, input_path=None):
        """Return the given path, or the default storage path if none is given."""
        return input_path if input_path else self.default_storage_path

    def load(self, model, input_path=None):
        """Load a matrix for the given model from the resolved path."""
        return load_array(self.resolve_path(input_path), model)
