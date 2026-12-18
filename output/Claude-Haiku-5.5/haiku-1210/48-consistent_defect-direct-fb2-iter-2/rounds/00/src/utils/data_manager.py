"""Saving and loading of maze matrices."""

import json
import os

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices as JSON and loads them from NumPy or JSON files."""

    def __init__(self):
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix in JSON format (metadata is not saved).

        Args:
            maze_matrix: 2D numpy array with 0/1 values.
            save_path: Destination file path; must end with ".json".

        Returns:
            dict: ``success``, ``message``, ``file_path``, ``file_size_bytes``.
        """
        if not isinstance(save_path, str) or not save_path:
            return self._fail("save_path must be a non-empty string")
        if not save_path.lower().endswith(".json"):
            return self._fail("save_path must have the .json extension")
        errors = self.validator.check_format(maze_matrix)
        if errors:
            return self._fail("invalid maze matrix: " + "; ".join(errors))
        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": maze_matrix.astype(np.int64).tolist()}
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(save_path)
        except (OSError, TypeError, ValueError) as exc:
            return self._fail(f"failed to save maze: {exc}")
        return {
            "success": True,
            "message": "maze saved successfully",
            "file_path": os.path.abspath(save_path),
            "file_size_bytes": int(size),
        }

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy file (or .json written by save_maze).

        The file is validated for format and integrity. Metadata is not loaded.

        Returns:
            dict: ``success``, ``message``, ``status`` ("loaded" or "failed"),
            ``maze_matrix`` (numpy.ndarray or None).
        """
        if not isinstance(load_path, str) or not load_path:
            return self._load_fail("load_path must be a non-empty string")
        if not os.path.isfile(load_path):
            return self._load_fail(f"file not found: {load_path}")
        lower = load_path.lower()
        try:
            if lower.endswith(".npy"):
                maze = np.load(load_path, allow_pickle=False)
            elif lower.endswith(".json"):
                with open(load_path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, dict) or "maze_matrix" not in data:
                    return self._load_fail("JSON file does not contain a 'maze_matrix' entry")
                maze = np.array(data["maze_matrix"])
            else:
                return self._load_fail("unsupported file format; use .npy or .json")
        except (OSError, ValueError, EOFError, json.JSONDecodeError) as exc:
            return self._load_fail(f"file is corrupt or unreadable: {exc}")

        errors = self.validator.check_format(maze)
        if errors:
            return self._load_fail("invalid maze data: " + "; ".join(errors))
        return {
            "success": True,
            "message": "maze loaded successfully",
            "status": "loaded",
            "maze_matrix": maze,
        }

    @staticmethod
    def _fail(message):
        return {"success": False, "message": message, "file_path": None, "file_size_bytes": 0}

    @staticmethod
    def _load_fail(message):
        return {"success": False, "message": message, "status": "failed", "maze_matrix": None}
