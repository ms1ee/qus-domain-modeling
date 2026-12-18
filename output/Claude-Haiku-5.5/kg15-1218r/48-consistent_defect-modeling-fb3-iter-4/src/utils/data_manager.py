"""Saving and loading of maze data (JSON and NumPy formats)."""

import json
import os

import numpy as np

from algorithms.common import check_maze_matrix


class DataManager:
    """Persists maze matrices. Metadata is not stored or loaded."""

    def __init__(self):
        self.save_path = None
        self.load_path = None
        self.file_size = 0

    @staticmethod
    def _fail(message, path=None):
        return {"success": False, "path": path, "maze_matrix": None,
                "file_size": 0, "error_message": message}

    def _prepare_directory(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)

    def save_maze(self, maze_matrix, save_path):
        """Save the maze matrix as a JSON file.

        Returns:
            dict with success, path, file_size and error_message.
        """
        error = check_maze_matrix(maze_matrix)
        if error:
            return self._fail(error, save_path)
        if not isinstance(save_path, str) or not save_path.lower().endswith(".json"):
            return self._fail("save path must be a string ending with .json", save_path)
        try:
            self._prepare_directory(save_path)
            payload = {"maze_matrix": maze_matrix.astype(np.int64).tolist()}
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            self.save_path = save_path
            self.file_size = os.path.getsize(save_path)
        except OSError as exc:
            return self._fail(f"cannot write file: {exc}", save_path)
        return {"success": True, "path": save_path,
                "file_size": self.file_size, "error_message": None}

    def save_npy(self, maze_matrix, save_path):
        """Save the maze matrix in NumPy binary (.npy) format."""
        error = check_maze_matrix(maze_matrix)
        if error:
            return self._fail(error, save_path)
        if not isinstance(save_path, str) or not save_path.lower().endswith(".npy"):
            return self._fail("save path must be a string ending with .npy", save_path)
        try:
            self._prepare_directory(save_path)
            np.save(save_path, maze_matrix, allow_pickle=False)
            self.save_path = save_path
            self.file_size = os.path.getsize(save_path)
        except OSError as exc:
            return self._fail(f"cannot write file: {exc}", save_path)
        return {"success": True, "path": save_path,
                "file_size": self.file_size, "error_message": None}

    def load_maze(self, load_path):
        """Load and validate a maze from a .npy or .json file.

        Returns:
            dict with success, maze_matrix, file_size and error_message.
        """
        if not isinstance(load_path, str) or not os.path.isfile(load_path):
            return self._fail(f"file not found: {load_path}", load_path)
        lower = load_path.lower()
        try:
            if lower.endswith(".npy"):
                data = np.load(load_path, allow_pickle=False)
            elif lower.endswith(".json"):
                with open(load_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    return self._fail("JSON file does not contain 'maze_matrix'", load_path)
                data = np.array(payload["maze_matrix"], dtype=np.uint8)
            else:
                return self._fail("unsupported file format; use .npy or .json", load_path)
        except (OSError, ValueError, EOFError, json.JSONDecodeError) as exc:
            return self._fail(f"invalid or corrupted file: {exc}", load_path)

        error = check_maze_matrix(data)
        if error:
            return self._fail(f"invalid maze data: {error}", load_path)
        self.load_path = load_path
        self.file_size = os.path.getsize(load_path)
        return {"success": True, "path": load_path, "maze_matrix": data,
                "file_size": self.file_size, "error_message": None}
