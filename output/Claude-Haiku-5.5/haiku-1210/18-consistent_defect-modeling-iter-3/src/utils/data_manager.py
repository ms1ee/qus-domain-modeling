"""Data management: default storage path and CSV persistence."""

import os

import numpy as np

from errors import FileError
from utils.matrixFromFile import load_array

DEFAULT_STORAGE_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
)


class DataManager:
    """Manages matrix data files.

    Reading uses whitespace-separated TXT files; saved matrix files are
    stored as comma-separated values in the default storage path.
    """

    def __init__(self, default_storage_path=DEFAULT_STORAGE_PATH, delimiter=","):
        self.default_storage_path = default_storage_path
        self.delimiter = delimiter

    def resolve_input_path(self, path):
        """Return an existing path for the input.

        If `path` exists as given, it is returned unchanged. Otherwise, if the
        file exists in the default storage path, that path is returned.
        Otherwise `path` is returned unchanged (and loading reports the error).
        """
        if os.path.isfile(path):
            return path
        candidate = os.path.join(self.default_storage_path, path)
        if os.path.isfile(candidate):
            return candidate
        return path

    def load_matrix(self, path, model):
        """Load a matrix for the given algorithm model code."""
        return load_array(self.resolve_input_path(path), model)

    def save_matrix(self, A, file_name):
        """Save a matrix as comma-separated values under the default storage path."""
        path = os.path.join(self.default_storage_path, file_name)
        try:
            os.makedirs(self.default_storage_path, exist_ok=True)
            np.savetxt(path, np.asarray(A, dtype=float), delimiter=self.delimiter, fmt="%.17g")
        except OSError as exc:
            raise FileError(path, f"cannot write file: {exc.strerror or exc}")
        return path
