import os

from utils.matrixFromFile import load_array


_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DATA_PATH = os.path.join(_PROJECT_ROOT, "data", "matrix.txt")


class DataManager:
    """Manages the default matrix data path and loads matrices from files."""

    def __init__(self, defaultDataPath=None):
        self.defaultDataPath = defaultDataPath or DEFAULT_DATA_PATH

    def resolve_path(self, input_path=None):
        """Return the given path, or the default data path when none is given."""
        if input_path is None or input_path == "":
            if not self.defaultDataPath:
                raise ValueError("no input file given and no default data path configured")
            return self.defaultDataPath
        return input_path

    def load_matrix(self, path, model):
        """Load a matrix from the given file for the given model."""
        return load_array(path, model)
