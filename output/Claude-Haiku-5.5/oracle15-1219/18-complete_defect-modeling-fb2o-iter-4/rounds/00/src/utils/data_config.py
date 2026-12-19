import os


DEFAULT_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data",
)
DEFAULT_DATA_FILE_NAME = "matrix.txt"


class DataStorageConfig:
    """Manages the default data storage path for matrix input files."""

    def __init__(self, defaultDataPath=DEFAULT_DATA_DIR, defaultFileName=DEFAULT_DATA_FILE_NAME):
        self.defaultDataPath = defaultDataPath
        self.defaultFileName = defaultFileName

    def get_default_file_path(self) -> str:
        return os.path.join(self.defaultDataPath, self.defaultFileName)
