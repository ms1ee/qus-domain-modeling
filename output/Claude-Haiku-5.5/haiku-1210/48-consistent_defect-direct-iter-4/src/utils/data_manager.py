"""Saving and loading of maze data."""

import json
import os

import numpy as np

from algorithms.grid import check_maze_matrix
from config import JSON_FORMAT_NAME, JSON_FORMAT_VERSION
from maze_validator import MazeValidator


def _load_failure(message):
    return {
        "success": False,
        "maze_matrix": None,
        "load_status": "failed",
        "error": message,
    }


class DataManager:
    """Handles JSON saving and NPY loading of maze matrices."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix to a .json file.

        Returns:
            dict with success, save_path, file_size_bytes and error.
        """
        try:
            grid = check_maze_matrix(maze_matrix)
            if not isinstance(save_path, str) or not save_path:
                raise ValueError("save_path must be a non-empty string")
            if os.path.splitext(save_path)[1].lower() != ".json":
                raise ValueError("save_path must have a .json extension")
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            payload = {
                "format": JSON_FORMAT_NAME,
                "version": JSON_FORMAT_VERSION,
                "shape": list(grid.shape),
                "dtype": "uint8",
                "maze_matrix": grid.tolist(),
            }
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(save_path)
        except (TypeError, ValueError, OSError) as exc:
            return {
                "success": False,
                "save_path": save_path,
                "file_size_bytes": 0,
                "error": str(exc),
            }
        return {
            "success": True,
            "save_path": os.path.abspath(save_path),
            "file_size_bytes": size,
            "error": None,
        }

    def load_maze(self, load_path):
        """Load and format-check a maze matrix from a .npy file.

        Metadata is not loaded; only the maze matrix is returned.

        Returns:
            dict with success, maze_matrix (uint8 ndarray or None),
            load_status ("success" or "failed") and error.
        """
        if not isinstance(load_path, str) or not load_path:
            return _load_failure("load_path must be a non-empty string")
        if not os.path.isfile(load_path):
            return _load_failure(f"file not found: {load_path}")
        if os.path.splitext(load_path)[1].lower() != ".npy":
            return _load_failure("only .npy files are supported")
        try:
            data = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return _load_failure(f"file is not a valid or intact .npy file: {exc}")
        if not isinstance(data, np.ndarray):
            return _load_failure("npy file does not contain a single array")
        try:
            grid = check_maze_matrix(data)
        except (TypeError, ValueError) as exc:
            return _load_failure(f"invalid maze data: {exc}")
        return {
            "success": True,
            "maze_matrix": grid,
            "load_status": "success",
            "error": None,
        }

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a .npy maze and run the validator on it."""
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"loaded": loaded, "validation": None}
        validation = MazeValidator().validate(
            loaded["maze_matrix"], start_point=start_point, end_point=end_point
        )
        return {"loaded": loaded, "validation": validation}
