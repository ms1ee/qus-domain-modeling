"""Default data storage path management and matrix persistence."""

import os

import numpy as np

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STORAGE_PATH = os.path.abspath(os.path.join(_SRC_DIR, "..", "data"))


class DataManager:
    """Resolves input paths against the default storage directory and saves matrices."""

    def __init__(self, default_storage_path=DEFAULT_STORAGE_PATH):
        self.defaultStoragePath = default_storage_path

    def resolve_path(self, path):
        """Return an existing file path for ``path``.

        The path is used as given if it exists; otherwise it is looked up
        relative to the default storage directory. If neither exists, the
        original path is returned so the caller can report the error.
        """
        if os.path.isfile(path):
            return path
        candidate = os.path.join(self.defaultStoragePath, path)
        if os.path.isfile(candidate):
            return candidate
        return path

    def save_matrix(self, A, file_name):
        """Save matrix ``A`` as comma-separated values in the default storage directory."""
        os.makedirs(self.defaultStoragePath, exist_ok=True)
        full_path = os.path.join(self.defaultStoragePath, file_name)
        matrix = np.atleast_2d(np.asarray(A, dtype=float))
        with open(full_path, "w", encoding="utf-8") as handle:
            for row in matrix:
                handle.write(",".join(repr(float(v)) for v in row) + "\n")
        return full_path
