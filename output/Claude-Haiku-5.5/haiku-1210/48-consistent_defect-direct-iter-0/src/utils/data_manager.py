"""Saving, loading and validating maze data files."""

import json
import os

import numpy as np

from config import JSON_EXTENSION, NPY_EXTENSION
from maze_validator import MazeValidator


class DataManager:
    """Reads and writes maze matrices on disk."""

    def __init__(self, validator=None):
        self._validator = validator if validator is not None else MazeValidator()

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as JSON (metadata is not stored).

        Returns:
            dict with success, path, file_size_bytes, file_size_text, error.
        """
        result = {"success": False, "path": None, "file_size_bytes": 0,
                  "file_size_text": "0.00 KB", "error": None}
        report = self._validator.validate(maze_matrix)
        if not report["valid"]:
            return self._fail(result, "Cannot save invalid maze: " + report["error_message"])
        if not isinstance(save_path, (str, os.PathLike)):
            return self._fail(result, f"save_path must be a string path, got {type(save_path).__name__}")
        path = os.fspath(save_path)
        if not isinstance(path, str) or os.path.splitext(path)[1].lower() != JSON_EXTENSION:
            return self._fail(result, f"save_path must have a {JSON_EXTENSION} extension")
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"maze_matrix": maze_matrix.tolist()}, handle)
            size = os.path.getsize(path)
        except (OSError, TypeError, ValueError) as exc:
            return self._fail(result, f"Failed to save maze: {exc}")
        result.update(success=True, path=os.path.abspath(path), file_size_bytes=size,
                      file_size_text=f"{size / 1024:.2f} KB")
        return result

    def load_maze(self, load_path):
        """Load and validate a maze stored in .npy format.

        Returns:
            dict with success, maze_matrix (numpy array or None), error.
        """
        result = {"success": False, "maze_matrix": None, "error": None}
        if not isinstance(load_path, (str, os.PathLike)):
            return self._fail(result, f"load_path must be a string path, got {type(load_path).__name__}")
        path = os.fspath(load_path)
        if not isinstance(path, str) or os.path.splitext(path)[1].lower() != NPY_EXTENSION:
            return self._fail(result, f"load_path must have a {NPY_EXTENSION} extension")
        if not os.path.isfile(path):
            return self._fail(result, f"File not found: {path}")
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:  # any read/parse failure means a bad or corrupt file
            return self._fail(result, f"Invalid or corrupted .npy file: {exc}")
        report = self._validator.validate(data)
        if not report["valid"]:
            return self._fail(result, "Loaded maze failed validation: " + report["error_message"])
        result.update(success=True, maze_matrix=data)
        return result

    @staticmethod
    def _fail(result, message):
        result["success"] = False
        result["error"] = message
        return result
