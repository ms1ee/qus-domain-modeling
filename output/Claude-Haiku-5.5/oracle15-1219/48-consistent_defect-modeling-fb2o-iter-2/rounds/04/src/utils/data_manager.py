"""Saving and loading of maze matrices."""

import json
import os

import numpy as np

from maze_common import validate_maze_array


class DataManager:
    """Persists maze matrices as JSON and loads them from NumPy or JSON files."""

    SAVE_EXTENSION = ".json"
    LOAD_EXTENSIONS = (".npy", ".json")

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path
        self.load_path = load_path

    def save_maze(self, maze_matrix, save_path=None):
        """Save a maze as JSON. Metadata is not stored.

        Returns a dict with success, error, file_path and file_size (bytes).
        """
        path = save_path if save_path is not None else self.save_path
        try:
            arr = validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._save_failure(str(exc))
        if not path or not isinstance(path, str):
            return self._save_failure("save path must be a non-empty string")
        if not path.lower().endswith(self.SAVE_EXTENSION):
            return self._save_failure("save path must end with '.json'")
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"maze_matrix": arr.tolist()}, handle)
            size = os.path.getsize(path)
        except OSError as exc:
            return self._save_failure(f"failed to write file: {exc}")
        return {
            "success": True,
            "error": "",
            "file_path": path,
            "file_size": size,
            "message": f"saved maze to {path} ({size} bytes)",
        }

    def load_maze(self, load_path=None):
        """Load and validate a maze from .npy (or .json) file.

        Returns a dict with success, error, maze_matrix (uint8) and file_path.
        """
        path = load_path if load_path is not None else self.load_path
        if not path or not isinstance(path, str):
            return self._load_failure("load path must be a non-empty string")
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        ext = os.path.splitext(path)[1].lower()
        if ext not in self.LOAD_EXTENSIONS:
            return self._load_failure(
                f"unsupported file format '{ext}'; expected .npy"
            )
        try:
            if ext == ".npy":
                data = np.load(path, allow_pickle=False)
            else:
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    raise ValueError("JSON file does not contain a 'maze_matrix' key")
                data = np.asarray(payload["maze_matrix"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return self._load_failure(f"file format or integrity check failed: {exc}")
        try:
            arr = validate_maze_array(data)
        except (TypeError, ValueError) as exc:
            return self._load_failure(f"invalid maze data: {exc}")
        return {
            "success": True,
            "error": "",
            "maze_matrix": arr,
            "file_path": path,
        }

    @staticmethod
    def _save_failure(message):
        return {"success": False, "error": message, "file_path": None, "file_size": 0}

    @staticmethod
    def _load_failure(message):
        return {"success": False, "error": message, "maze_matrix": None, "file_path": None}
