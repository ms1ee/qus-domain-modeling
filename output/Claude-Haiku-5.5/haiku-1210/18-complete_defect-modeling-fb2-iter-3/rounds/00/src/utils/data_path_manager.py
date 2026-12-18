import os


class DataPathManager:
    """Manages the default directory where matrix data files are stored."""

    DEFAULT_FILE_NAME = "matrix.txt"

    def __init__(self, default_data_path=None):
        if default_data_path is None:
            src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            default_data_path = os.path.join(src_dir, "data")
        self.default_data_path = default_data_path

    def resolve(self, path):
        """
        Resolve a user-supplied path. Absolute paths and paths that exist as
        given are used directly; otherwise the path is looked up under the
        default data directory. If nothing is found, the original path is
        returned so the reader can report a clear error.
        """
        if os.path.isabs(path) or os.path.exists(path):
            return path
        candidate = os.path.join(self.default_data_path, path)
        if os.path.exists(candidate):
            return candidate
        return path

    def default_input_file(self):
        return os.path.join(self.default_data_path, self.DEFAULT_FILE_NAME)
