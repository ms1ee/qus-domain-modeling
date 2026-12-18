import os

from utils.matrixFromFile import load_array

DEFAULT_DATA_FILE = "matrix.txt"


class DataManager:
    """Manages the default data storage location and matrix loading."""

    def __init__(self, defaultStoragePath=None):
        if defaultStoragePath is None:
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            defaultStoragePath = os.path.join(project_root, "data")
        self.defaultStoragePath = defaultStoragePath

    def default_file_path(self):
        return os.path.join(self.defaultStoragePath, DEFAULT_DATA_FILE)

    def load_matrix(self, path, model):
        return load_array(path, model)
