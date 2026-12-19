"""Default data storage path management."""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STORAGE_PATH = os.path.join(os.path.dirname(SRC_DIR), "data")


class DefaultPathManager:
    """Manages the default directory where matrix data files are stored."""

    def __init__(self, default_storage_path=DEFAULT_STORAGE_PATH):
        self.default_storage_path = default_storage_path

    def resolve(self, path):
        """Resolve a user-supplied path.

        An existing path (or an absolute path) is returned unchanged. A bare
        file name that does not exist in the working directory is looked up
        in the default storage directory if it exists there.
        """
        if os.path.isabs(path) or os.path.exists(path):
            return path
        candidate = os.path.join(self.default_storage_path, path)
        if os.path.exists(candidate):
            return candidate
        return path

    def default_file(self, file_name):
        """Return the full path of a file inside the default storage directory."""
        return os.path.join(self.default_storage_path, file_name)
