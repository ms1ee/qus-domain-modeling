"""Default data storage path management."""
import os


class DataManager:
    """Manages the default storage location of matrix data files.

    The default storage path is the 'data' directory in the project root,
    unless the environment variable MATRIX_TOOLKIT_DATA is set.
    """
    DEFAULT_INPUT_NAME = "matrix.txt"

    def __init__(self, defaultStoragePath=None):
        if defaultStoragePath is None:
            defaultStoragePath = os.environ.get("MATRIX_TOOLKIT_DATA")
        if not defaultStoragePath:
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            defaultStoragePath = os.path.join(project_root, "data")
        self.defaultStoragePath = os.path.abspath(defaultStoragePath)

    def default_input_path(self) -> str:
        return os.path.join(self.defaultStoragePath, self.DEFAULT_INPUT_NAME)
