"""Default data storage path management."""

import os


class DataManager:
    """Manages the default storage directory for matrix data files."""

    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    DEFAULT_STORAGE_PATH = os.path.join(PROJECT_ROOT, "data")

    def __init__(self, default_storage_path=None):
        self.default_storage_path = default_storage_path or self.DEFAULT_STORAGE_PATH

    def resolve(self, path):
        """Resolve a user-supplied path.

        Absolute paths and paths that exist relative to the current directory
        are returned unchanged. Otherwise, if the file exists in the default
        storage directory, that location is returned. If nothing is found, the
        original path is returned so that the caller reports a clear error.
        """
        if os.path.isabs(path) or os.path.exists(path):
            return path
        candidate = os.path.join(self.default_storage_path, path)
        if os.path.exists(candidate):
            return candidate
        return path

    def file_path(self, name):
        """Return the full path of a file inside the default storage directory."""
        return os.path.join(self.default_storage_path, name)
