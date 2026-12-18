"""Default data path management."""

import os


class DefaultDataPathManager:
    """Manages the default directory where matrix data files are stored."""

    DEFAULT_FILE_NAME = "matrix.txt"

    def __init__(self, defaultDirectory=None):
        if defaultDirectory is None:
            src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            defaultDirectory = os.path.join(src_dir, "data")
        self.defaultDirectory = defaultDirectory

    def default_input_path(self):
        """Return the default matrix file path."""
        return os.path.join(self.defaultDirectory, self.DEFAULT_FILE_NAME)

    def resolve(self, input_path=None):
        """Resolve the input path.

        - None -> default data file path.
        - Existing path (absolute or relative to CWD) -> returned unchanged.
        - Otherwise, if the file exists inside the default directory -> that path.
        - Otherwise the given path is returned unchanged (so the caller reports it).
        """
        if input_path is None:
            return self.default_input_path()
        if os.path.exists(input_path):
            return input_path
        candidate = os.path.join(self.defaultDirectory, input_path)
        if os.path.exists(candidate):
            return candidate
        return input_path
