"""Default data storage path management."""

import os


class StorageConfig:
    """Manages the default location of matrix data files."""

    DEFAULT_FILE_NAME = "matrix.txt"

    def __init__(self, defaultDataPath=None):
        if defaultDataPath is None:
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            defaultDataPath = os.path.join(os.path.dirname(project_root), "data")
        self.defaultDataPath = defaultDataPath

    @property
    def default_file(self):
        return os.path.join(self.defaultDataPath, self.DEFAULT_FILE_NAME)

    def resolve(self, input_path):
        """Return the input path if given, otherwise the default data file."""
        if input_path:
            return input_path
        return self.default_file
