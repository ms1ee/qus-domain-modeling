"""Saving and loading of maze data in JSON and numpy (.npy) formats."""

import json
import os

import numpy as np

from config import JSON_SUFFIX, NPY_SUFFIX
from maze_validator import MazeValidator, to_maze_array, invalid_values


class DataManager:
    """Persists maze matrices to disk and loads them back with validation."""

    def __init__(self, save_path="", load_path=""):
        self.save_path = save_path
        self.load_path = load_path

    def save_maze(self, maze_matrix, save_path=None):
        """Save a maze matrix as a JSON file.

        Returns:
            dict with success, save_path, file_size (bytes) and error.
        """
        path = save_path if save_path is not None else self.save_path
        if not isinstance(path, str) or not path.lower().endswith(JSON_SUFFIX):
            return self._failure(path, f"save path must be a string ending with {JSON_SUFFIX}")
        try:
            arr = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._failure(path, str(exc))
        bad = invalid_values(arr)
        if bad:
            return self._failure(path, f"maze matrix contains values other than 0 and 1: {bad}")

        payload = {
            "maze_matrix": arr.tolist(),
            "dtype": str(arr.dtype),
            "rows": int(arr.shape[0]),
            "columns": int(arr.shape[1]),
        }
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            file_size = os.path.getsize(path)
        except OSError as exc:
            return self._failure(path, f"could not write file: {exc}")

        return {
            "success": True,
            "save_path": path,
            "file_size": int(file_size),
            "error": None,
        }

    def load_maze(self, load_path=None):
        """Load a maze matrix from a .npy (or .json) file and validate its integrity.

        Metadata stored in the file is not loaded; only the maze matrix is returned.

        Returns:
            dict with success, maze_matrix (numpy.ndarray or None), load_path and error.
        """
        path = load_path if load_path is not None else self.load_path
        if not isinstance(path, str) or not path:
            return self._load_failure(path, "load path must be a non-empty string")
        if not os.path.isfile(path):
            return self._load_failure(path, f"file not found: {path}")

        lower = path.lower()
        try:
            if lower.endswith(NPY_SUFFIX):
                raw = np.load(path, allow_pickle=False)
            elif lower.endswith(JSON_SUFFIX):
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, dict) or "maze_matrix" not in data:
                    return self._load_failure(path, "JSON file does not contain 'maze_matrix'")
                raw = np.array(data["maze_matrix"])
            else:
                return self._load_failure(
                    path, f"unsupported file format; use {NPY_SUFFIX} or {JSON_SUFFIX}")
        except Exception as exc:  # file format / integrity problems
            return self._load_failure(path, f"file format or integrity error: {exc}")

        try:
            arr = to_maze_array(raw)
        except (TypeError, ValueError) as exc:
            return self._load_failure(path, str(exc))

        validation = MazeValidator(check_values_only=True).validate(arr)
        if not validation["valid"]:
            return self._load_failure(path, validation["error"])

        return {
            "success": True,
            "maze_matrix": arr,
            "load_path": path,
            "error": None,
        }

    @staticmethod
    def _failure(path, message):
        return {"success": False, "save_path": path, "file_size": 0, "error": message}

    @staticmethod
    def _load_failure(path, message):
        return {"success": False, "maze_matrix": None, "load_path": path, "error": message}
