"""Maze data persistence: JSON saving and NumPy (.npy) loading with validation."""

import json
import os

import numpy as np

from algorithms.common import check_maze_matrix
from config import JSON_INDENT


class DataManager:
    """Save and load maze matrices."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix to a .json file.

        Returns:
            dict with keys success, file_path, file_size (bytes) and message.
        """
        try:
            maze = check_maze_matrix(maze_matrix)
            path = str(save_path)
            if os.path.splitext(path)[1].lower() != ".json":
                raise ValueError("save path must have a .json extension")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": maze.tolist()}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=JSON_INDENT)
            file_size = os.path.getsize(path)
        except Exception as exc:  # noqa: BLE001 - report any failure as a status
            return {"success": False, "file_path": None, "file_size": 0, "message": str(exc)}
        return {
            "success": True,
            "file_path": path,
            "file_size": file_size,
            "message": f"maze saved to {path} ({file_size} bytes)",
        }

    def save_npy(self, maze_matrix, save_path):
        """Save a maze matrix to a .npy file (helper for creating data files)."""
        try:
            maze = check_maze_matrix(maze_matrix)
            path = str(save_path)
            if os.path.splitext(path)[1].lower() != ".npy":
                raise ValueError("save path must have a .npy extension")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            file_size = os.path.getsize(path)
        except Exception as exc:  # noqa: BLE001
            return {"success": False, "file_path": None, "file_size": 0, "message": str(exc)}
        return {
            "success": True,
            "file_path": path,
            "file_size": file_size,
            "message": f"maze saved to {path} ({file_size} bytes)",
        }

    def load_maze(self, load_path):
        """Load and validate a maze from a .npy file.

        Metadata is not loaded. Connectivity is not checked here; use
        MazeValidator for reachability checks.

        Returns:
            dict with keys success, maze_matrix (ndarray or None) and message.
        """
        path = str(load_path)
        if os.path.splitext(path)[1].lower() != ".npy":
            return self._load_failure(f"unsupported file format for {path!r}; expected .npy")
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path!r}")
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:  # noqa: BLE001 - corrupt or unreadable file
            return self._load_failure(f"failed to read {path!r}: {exc}")
        if not isinstance(data, np.ndarray):
            return self._load_failure("file does not contain a numpy array")
        try:
            maze = check_maze_matrix(data)
        except (TypeError, ValueError) as exc:
            return self._load_failure(f"invalid maze data in {path!r}: {exc}")
        return {"success": True, "maze_matrix": maze, "message": f"maze loaded from {path}"}

    @staticmethod
    def _load_failure(message):
        return {"success": False, "maze_matrix": None, "message": message}
