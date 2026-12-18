"""Data management: default storage path and matrix file discovery."""
import os
from typing import List, Optional


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DataManager:
    DEFAULT_FILE_NAME = "matrix.txt"

    def __init__(self, defaultStoragePath: Optional[str] = None):
        if defaultStoragePath is None:
            defaultStoragePath = os.path.join(PROJECT_ROOT, "data")
        self.defaultStoragePath = defaultStoragePath

    def resolve_input(self, path: Optional[str] = None) -> str:
        """Resolve the matrix file path.

        If no path is given, the default file name is used. A relative path
        is looked up first as given, then inside the default storage path.
        If nothing exists, the (unresolved) path is returned so that the
        loader can report a clear file error.
        """
        if not path:
            path = self.DEFAULT_FILE_NAME
        if os.path.isabs(path) or os.path.exists(path):
            return path
        candidate = os.path.join(self.defaultStoragePath, path)
        if os.path.exists(candidate):
            return candidate
        return path

    def list_matrix_files(self) -> List[str]:
        if not os.path.isdir(self.defaultStoragePath):
            return []
        return sorted(
            os.path.join(self.defaultStoragePath, name)
            for name in os.listdir(self.defaultStoragePath)
            if name.lower().endswith(".txt")
        )
