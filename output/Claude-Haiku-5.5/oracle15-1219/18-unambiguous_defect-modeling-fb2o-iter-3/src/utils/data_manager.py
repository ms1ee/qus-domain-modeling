"""Default data storage path management."""

import os


class DataManager:
    """Manages the default storage location for matrix data files."""

    DEFAULT_FILE_NAME = "matrix.txt"

    def __init__(self, default_storage_path=None):
        if default_storage_path is None:
            project_root = os.path.normpath(
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
            )
            default_storage_path = os.path.join(project_root, "data")
        self.default_storage_path = default_storage_path

    def default_input_path(self):
        return os.path.join(self.default_storage_path, self.DEFAULT_FILE_NAME)

    def resolve_input_path(self, path=None):
        """Return the given path, or the default input path when none is given."""
        if path:
            return path
        return self.default_input_path()
