"""Default data storage path management and data loading."""
import os

from utils.matrixFromFile import load_array


_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_PATH = os.path.normpath(os.path.join(_SRC_DIR, "..", "data", "matrix.txt"))


class DataStore:
    """Holds the default location of matrix data files."""

    def __init__(self, defaultPath=DEFAULT_DATA_PATH):
        self.defaultPath = defaultPath

    def get_default_path(self):
        return self.defaultPath


class DataManager:
    """Resolves the input file (explicit or default) and loads matrices."""

    def __init__(self, inputFilePath=None, store=None):
        self.inputFilePath = inputFilePath
        self.store = store if store is not None else DataStore()

    def resolve_path(self):
        if self.inputFilePath is not None:
            return self.inputFilePath
        return self.store.get_default_path()

    def load(self, model):
        return load_array(self.resolve_path(), model)
