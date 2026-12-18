"""Saving and loading of maze data in JSON and NumPy formats."""

import json
import os

import numpy as np

from algorithms.common import check_maze_matrix
from config import JSON_EXTENSION, NPY_EXTENSION
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices. Metadata is intentionally not stored or loaded."""

    def __init__(self):
        self._validator = MazeValidator()

    @staticmethod
    def _check_extension(path, extension):
        if not isinstance(path, str):
            raise TypeError(f"file path must be a string, got {type(path).__name__}")
        if not path.lower().endswith(extension):
            raise ValueError(f"file path must end with '{extension}', got '{path}'")
        return path

    @staticmethod
    def _prepare_directory(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as JSON.

        Returns:
            dict with success, save_path, file_size and error.
        """
        result = {"success": False, "save_path": None, "file_size": 0, "error": None}
        try:
            maze = check_maze_matrix(maze_matrix)
            path = self._check_extension(save_path, JSON_EXTENSION)
            self._prepare_directory(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"maze_matrix": maze.tolist()}, handle)
            result.update(success=True, save_path=path, file_size=os.path.getsize(path))
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def save_maze_npy(self, maze_matrix, save_path):
        """Save a maze matrix in NumPy .npy format."""
        result = {"success": False, "save_path": None, "file_size": 0, "error": None}
        try:
            maze = check_maze_matrix(maze_matrix)
            path = self._check_extension(save_path, NPY_EXTENSION)
            self._prepare_directory(path)
            np.save(path, maze, allow_pickle=False)
            result.update(success=True, save_path=path, file_size=os.path.getsize(path))
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def load_json_maze(self, load_path):
        """Load a maze matrix saved with save_maze."""
        result = {"success": False, "maze_matrix": None, "file_size": 0, "error": None}
        try:
            path = self._check_extension(load_path, JSON_EXTENSION)
            if not os.path.isfile(path):
                raise OSError(f"file not found: '{path}'")
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                raise ValueError("JSON file does not contain a 'maze_matrix' entry")
            data = np.array(payload["maze_matrix"], dtype=np.uint8)
            validation = self._validator.validate(data)
            if not validation["valid"]:
                raise ValueError("invalid maze data: " + validation["message"])
            result.update(success=True, maze_matrix=data, file_size=os.path.getsize(path))
        except (TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path):
        """Load a maze from a .npy file, checking file format and integrity.

        Returns:
            dict with success, maze_matrix, file_size and error.
        """
        result = {"success": False, "maze_matrix": None, "file_size": 0, "error": None}
        try:
            path = self._check_extension(load_path, NPY_EXTENSION)
            if not os.path.isfile(path):
                raise OSError(f"file not found: '{path}'")
            size = os.path.getsize(path)
            if size == 0:
                raise ValueError("file is empty and cannot be a valid .npy file")
            try:
                data = np.load(path, allow_pickle=False)
            except (ValueError, OSError, EOFError) as exc:
                raise ValueError(f"corrupted or unreadable .npy file: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array")
            validation = self._validator.validate(data)
            if not validation["valid"]:
                raise ValueError("invalid maze data: " + validation["message"])
            result.update(success=True, maze_matrix=data, file_size=size)
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result
