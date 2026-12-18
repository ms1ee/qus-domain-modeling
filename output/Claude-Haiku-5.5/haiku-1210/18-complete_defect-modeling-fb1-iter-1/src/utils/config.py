"""Configuration and default data storage path management."""

import os


SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DEFAULT_DATA_DIR = os.path.normpath(os.path.join(PROJECT_ROOT, "data"))
DEFAULT_DATA_PATH = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")
DEFAULT_MODEL = "LU"
SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


class DataStorageConfig:
    """Holds the default location of matrix data files."""

    def __init__(self, defaultDataPath=DEFAULT_DATA_PATH):
        self.defaultDataPath = defaultDataPath
