"""Saving and loading of maze matrices (JSON save, NPY load)."""

import json
import os

import numpy as np

from algorithms.common import validate_maze_matrix


class DataManager:
    """Persists maze matrices. Metadata is not saved or loaded."""

    def __init__(self):
        self.save_path = None
        self.load_path = None
        self.file_size = 0

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix to a .json file.

        Returns:
            dict with success, save_path, file_size (bytes) and error.
        """
        try:
            maze = validate_maze_matrix(maze_matrix)
            if not isinstance(save_path, str) or not save_path:
                raise ValueError("save_path must be a non-empty string")
            if os.path.splitext(save_path)[1].lower() != ".json":
                raise ValueError("save_path must have a .json extension")
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": maze.astype(np.int64).tolist()}
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            self.save_path = save_path
            self.file_size = os.path.getsize(save_path)
            return {
                "success": True,
                "save_path": save_path,
                "file_size": self.file_size,
                "error": None,
            }
        except (TypeError, ValueError, OSError) as exc:
            return {"success": False, "save_path": save_path, "file_size": 0, "error": str(exc)}

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy file with format and integrity checks.

        Returns:
            dict with success, maze_matrix (numpy.ndarray or None),
            load_status ('success' or 'failed') and error.
        """

        def failure(message):
            return {"success": False, "maze_matrix": None, "load_status": "failed", "error": message}

        if not isinstance(load_path, str) or not load_path:
            return failure("load_path must be a non-empty string")
        if not os.path.isfile(load_path):
            return failure(f"File not found: {load_path}")
        if os.path.splitext(load_path)[1].lower() != ".npy":
            return failure("Unsupported file format: load_path must have a .npy extension")
        try:
            data = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return failure(f"Corrupted or invalid .npy file: {exc}")
        if not isinstance(data, np.ndarray):
            return failure("Invalid file content: expected a single numpy array")
        try:
            validate_maze_matrix(data)
        except (TypeError, ValueError) as exc:
            return failure(f"Invalid maze data in file: {exc}")

        self.load_path = load_path
        self.file_size = os.path.getsize(load_path)
        return {
            "success": True,
            "maze_matrix": data,
            "load_status": "success",
            "error": None,
        }
