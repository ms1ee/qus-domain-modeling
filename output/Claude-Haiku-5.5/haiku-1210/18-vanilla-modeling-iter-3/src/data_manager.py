"""Data management: default storage path and matrix loading."""

import os

import numpy as np

from utils.matrixFromFile import load_array

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STORAGE_PATH = os.path.join(PROJECT_ROOT, "data", "matrix.txt")


class DataManager:
    """Manages the default data storage location and loads matrices from files."""

    def __init__(self, default_storage_path=None):
        self.default_storage_path = default_storage_path or DEFAULT_STORAGE_PATH

    def resolve_path(self, file_path=None) -> str:
        """Return the given file path, or the default storage path if none is given."""
        return file_path if file_path else self.default_storage_path

    def load_matrix(self, model, file_path=None) -> np.ndarray:
        """Load a matrix suitable for the given model from the resolved file path."""
        return load_array(self.resolve_path(file_path), model)
