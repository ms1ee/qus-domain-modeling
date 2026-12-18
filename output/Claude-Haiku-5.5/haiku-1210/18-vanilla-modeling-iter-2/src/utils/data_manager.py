"""Data management: default storage path and input file resolution."""
import os

from utils.matrixFromFile import load_array

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STORAGE_PATH = os.path.join(_PROJECT_ROOT, "data")
DEFAULT_FILE_NAME = "matrix.txt"


class DataManager:
    """Manages the default data storage location and loads matrices."""

    def __init__(self, defaultStoragePath: str = None):
        self.defaultStoragePath = defaultStoragePath or DEFAULT_STORAGE_PATH

    def resolve_input_path(self, path: str = None) -> str:
        """Resolves the input path.

        - None: the default data file inside the default storage path.
        - Existing or absolute paths are used as given.
        - Otherwise, the name is looked up inside the default storage path.
        """
        if path is None:
            return os.path.join(self.defaultStoragePath, DEFAULT_FILE_NAME)
        if os.path.isabs(path) or os.path.exists(path):
            return path
        candidate = os.path.join(self.defaultStoragePath, path)
        if os.path.exists(candidate):
            return candidate
        return path

    def load(self, path: str = None, model: str = "GR"):
        return load_array(self.resolve_input_path(path), model)
