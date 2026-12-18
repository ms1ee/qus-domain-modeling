"""Saving and loading of maze matrices (JSON save, .npy load)."""

import json
import os

import numpy as np

from algorithms.common import check_maze_matrix
from config import JSON_EXTENSION, NPY_EXTENSION


class DataManager:
    """Persists maze matrices. Metadata is not stored or loaded."""

    def __init__(self):
        self.save_path = ""
        self.load_path = ""
        self.file_size = 0

    def save_maze(self, maze_matrix, save_path):
        """Save the matrix as JSON. Returns dict with success, path, file_size, message."""
        result = {"success": False, "saved": False, "path": "", "file_size": 0, "message": ""}
        try:
            check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            result["message"] = "Cannot save maze: %s" % exc
            return result
        if not isinstance(save_path, str) or not save_path:
            result["message"] = "save_path must be a non-empty string"
            return result
        if os.path.splitext(save_path)[1].lower() != JSON_EXTENSION:
            result["message"] = "save_path must use the %s extension" % JSON_EXTENSION
            return result

        abs_path = os.path.abspath(save_path)
        try:
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            payload = {"maze_matrix": maze_matrix.tolist()}
            with open(abs_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(abs_path)
        except OSError as exc:
            result["message"] = "Failed to write file: %s" % exc
            return result

        self.save_path = abs_path
        self.file_size = size
        result.update(
            success=True,
            saved=True,
            path=abs_path,
            file_size=size,
            message="Maze saved to %s (%d bytes)" % (abs_path, size),
        )
        return result

    def save_npy(self, maze_matrix, save_path):
        """Save the matrix in numpy binary (.npy) format."""
        result = {"success": False, "saved": False, "path": "", "file_size": 0, "message": ""}
        try:
            check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            result["message"] = "Cannot save maze: %s" % exc
            return result
        if not isinstance(save_path, str) or not save_path:
            result["message"] = "save_path must be a non-empty string"
            return result
        if os.path.splitext(save_path)[1].lower() != NPY_EXTENSION:
            result["message"] = "save_path must use the %s extension" % NPY_EXTENSION
            return result

        abs_path = os.path.abspath(save_path)
        try:
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            np.save(abs_path, maze_matrix, allow_pickle=False)
            size = os.path.getsize(abs_path)
        except OSError as exc:
            result["message"] = "Failed to write file: %s" % exc
            return result

        self.save_path = abs_path
        self.file_size = size
        result.update(
            success=True,
            saved=True,
            path=abs_path,
            file_size=size,
            message="Maze saved to %s (%d bytes)" % (abs_path, size),
        )
        return result

    def load_maze(self, load_path):
        """Load a .npy maze. Returns dict with success, maze_matrix, message, file_size."""
        result = {"success": False, "loaded": False, "maze_matrix": None,
                  "path": "", "file_size": 0, "message": ""}
        if not isinstance(load_path, str) or not load_path:
            result["message"] = "load_path must be a non-empty string"
            return result
        if os.path.splitext(load_path)[1].lower() != NPY_EXTENSION:
            result["message"] = "Unsupported file format: expected a %s file" % NPY_EXTENSION
            return result

        abs_path = os.path.abspath(load_path)
        if not os.path.isfile(abs_path):
            result["message"] = "File not found: %s" % abs_path
            return result
        try:
            size = os.path.getsize(abs_path)
            if size == 0:
                result["message"] = "File is empty and cannot be a valid maze: %s" % abs_path
                return result
            matrix = np.load(abs_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["message"] = "Corrupted or invalid .npy file: %s" % exc
            return result

        if not isinstance(matrix, np.ndarray):
            result["message"] = "File does not contain a single numpy array"
            return result
        try:
            check_maze_matrix(matrix)
        except (TypeError, ValueError) as exc:
            result["message"] = "Loaded data is not a valid maze: %s" % exc
            return result

        self.load_path = abs_path
        self.file_size = size
        result.update(
            success=True,
            loaded=True,
            maze_matrix=matrix,
            path=abs_path,
            file_size=size,
            message="Maze loaded from %s" % abs_path,
        )
        return result
