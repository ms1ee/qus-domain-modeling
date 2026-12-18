"""Default data storage path management."""

import os


class StoragePathManager:
    """Manages the default location of matrix data files."""

    def __init__(self, default_data_path=None):
        if default_data_path is None:
            project_root = os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
            default_data_path = os.path.join(
                os.path.dirname(project_root), "data", "matrix.txt"
            )
        self.default_data_path = default_data_path

    def get_default_data_path(self):
        return self.default_data_path

    def get_data_directory(self):
        return os.path.dirname(self.default_data_path)
