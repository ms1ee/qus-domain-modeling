"""Default path configuration for matrix data files."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DefaultPathConfig:
    """Holds the default location of matrix data files."""

    def __init__(self, defaultDataPath=None):
        if defaultDataPath is None:
            defaultDataPath = os.path.join(PROJECT_ROOT, "data", "matrix.txt")
        self.defaultDataPath = defaultDataPath

    def get_default_path(self):
        return self.defaultDataPath
