"""Data management: default storage path and matrix loading."""

import os

from utils.matrixFromFile import load_array


DEFAULT_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DEFAULT_MATRIX_FILE = "matrix.txt"


class DataManager:
    """Manages the default data storage location and loads matrix files."""

    def __init__(self, defaultStoragePath=DEFAULT_DATA_DIR):
        self.defaultStoragePath = defaultStoragePath

    def default_file_path(self):
        return os.path.join(self.defaultStoragePath, DEFAULT_MATRIX_FILE)

    def resolve_path(self, input_path=None):
        if input_path is None:
            return self.default_file_path()
        if not str(input_path).strip():
            raise ValueError("--input path must not be empty.")
        return input_path

    def load_matrix(self, path, model):
        return load_array(path, model)
