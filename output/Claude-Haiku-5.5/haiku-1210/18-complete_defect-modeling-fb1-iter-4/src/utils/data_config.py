"""Default data path management."""
import os

# This file lives in src/utils/, so the project root is three levels up.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_PATH = os.path.join(PROJECT_ROOT, "data", "matrix.txt")


class DataConfig:
    def __init__(self, defaultDataPath: str = DEFAULT_DATA_PATH):
        self.defaultDataPath = defaultDataPath

    def get_default_path(self) -> str:
        return self.defaultDataPath

    def set_default_path(self, path: str) -> None:
        if not path:
            raise ValueError("default data path must be a non-empty string")
        self.defaultDataPath = path
