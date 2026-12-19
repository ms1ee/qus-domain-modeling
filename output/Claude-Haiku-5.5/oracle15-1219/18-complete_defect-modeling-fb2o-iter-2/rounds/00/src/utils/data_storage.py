"""Default data storage path management."""

import os


_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DEFAULT_DATA_PATH = os.path.join(PROJECT_ROOT, "data")


class DataStorageManager:
    """Resolves input file names against the default data directory."""

    def __init__(self, default_data_path=DEFAULT_DATA_PATH):
        self.default_data_path = default_data_path

    def resolve(self, path):
        """Return an existing file path for `path`.

        The path is used as given if it exists; otherwise, a relative path
        is looked up inside the default data directory.

        Raises:
            FileNotFoundError: if no matching file exists.
        """
        if os.path.isfile(path):
            return path

        candidate = os.path.join(self.default_data_path, path)
        if not os.path.isabs(path) and os.path.isfile(candidate):
            return candidate

        if os.path.isdir(path):
            raise FileNotFoundError(f"Input path is a directory, not a file: '{path}'")

        raise FileNotFoundError(
            f"Input file not found: '{path}' (also searched '{candidate}')"
        )
