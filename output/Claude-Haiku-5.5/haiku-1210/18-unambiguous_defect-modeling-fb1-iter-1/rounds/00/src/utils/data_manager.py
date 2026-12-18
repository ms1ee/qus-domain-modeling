"""Data management: default storage path and input file resolution."""

import os


class DataManager:
    """Manages the default data storage directory and resolves input files."""

    def __init__(self, default_storage_path=None):
        if default_storage_path is None:
            project_root = os.path.dirname(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            )
            default_storage_path = os.path.join(project_root, "data")
        self.default_storage_path = default_storage_path

    def resolve_path(self, path):
        """Return an existing file path for `path`.

        The path is used as given; if it does not exist, it is looked up
        inside the default storage directory.
        Raises FileNotFoundError or IsADirectoryError with a clear message.
        """
        if os.path.isdir(path):
            raise IsADirectoryError(f"'{path}' is a directory, not a data file")
        if os.path.isfile(path):
            return path

        candidate = os.path.join(self.default_storage_path, path)
        if os.path.isfile(candidate):
            return candidate

        raise FileNotFoundError(
            f"input file not found: '{path}' "
            f"(also searched '{self.default_storage_path}')"
        )
