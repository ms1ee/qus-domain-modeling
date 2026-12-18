"""Default data storage configuration."""

import os

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_PATH = os.path.join(_PROJECT_ROOT, "data", "matrix.txt")


class DefaultStorageConfig:
    """Holds the default location of matrix data files."""

    def __init__(self, default_path=DEFAULT_DATA_PATH):
        self.default_path = default_path
