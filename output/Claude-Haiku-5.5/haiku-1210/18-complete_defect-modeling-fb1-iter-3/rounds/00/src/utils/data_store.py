"""Default data storage path management."""

import os


class DataStore:
    """Manages the default directory where matrix data files are stored."""

    DEFAULT_FILE_NAME = "matrix.txt"

    def __init__(self, default_directory=None):
        if default_directory is None:
            src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            project_root = os.path.dirname(src_dir)
            default_directory = os.path.join(project_root, "data")
        self.default_directory = os.path.abspath(default_directory)

    def default_file(self):
        """Path of the default matrix data file."""
        return os.path.join(self.default_directory, self.DEFAULT_FILE_NAME)

    def resolve_input(self, path=None):
        """Resolve the input file path.

        - None: use the default data file.
        - Existing path (as given): used directly.
        - Otherwise: looked up inside the default directory.
        Raises FileNotFoundError with a clear message if nothing matches.
        """
        if path is None:
            candidate = self.default_file()
            if os.path.isfile(candidate):
                return candidate
            raise FileNotFoundError(
                f"No input file given and default data file not found: {candidate}"
            )

        if os.path.isfile(path):
            return os.path.abspath(path)

        candidate = os.path.join(self.default_directory, path)
        if os.path.isfile(candidate):
            return candidate

        raise FileNotFoundError(
            f"Input file not found: {path} (also searched in {self.default_directory})"
        )
