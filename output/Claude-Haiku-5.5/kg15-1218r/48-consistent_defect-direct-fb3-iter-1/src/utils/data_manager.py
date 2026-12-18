"""Saving and loading of maze matrices in JSON and NumPy formats."""

import json
import os

import numpy as np

from algorithms.common import as_maze_array
from config import JSON_INDENT, SUPPORTED_LOAD_EXTENSIONS, SUPPORTED_SAVE_EXTENSIONS


class DataManager:
    """Persist and restore maze matrices. Metadata is not stored."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze to a .json or .npy file.

        Returns:
            dict with keys: success, path, file_size (bytes), error.
        """
        try:
            maze = as_maze_array(maze_matrix)
            path = self._check_path(save_path, SUPPORTED_SAVE_EXTENSIONS)
            ext = os.path.splitext(path)[1].lower()
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if ext == ".json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump({"maze_matrix": maze.tolist()}, handle, indent=JSON_INDENT)
            else:
                with open(path, "wb") as handle:
                    np.save(handle, maze, allow_pickle=False)
            size = os.path.getsize(path)
        except (OSError, TypeError, ValueError) as exc:
            return {"success": False, "path": save_path, "file_size": 0,
                    "error": f"failed to save maze: {exc}"}
        return {"success": True, "path": path, "file_size": size, "error": None}

    def load_maze(self, load_path):
        """Load a maze from a .npy (or .json) file.

        Returns:
            dict with keys: success, status ("loaded" or "failed"),
            maze_matrix (uint8 ndarray or None), path, error.
        """
        try:
            path = self._check_path(load_path, SUPPORTED_LOAD_EXTENSIONS, must_exist=True)
            ext = os.path.splitext(path)[1].lower()
            if ext == ".npy":
                data = np.load(path, allow_pickle=False)
            else:
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    raise ValueError("JSON file does not contain a 'maze_matrix' entry")
                data = np.asarray(payload["maze_matrix"])
            maze = as_maze_array(data)
        except (OSError, TypeError, ValueError, EOFError) as exc:
            return {"success": False, "status": "failed", "maze_matrix": None,
                    "path": load_path, "error": f"failed to load maze: {exc}"}
        return {"success": True, "status": "loaded", "maze_matrix": maze,
                "path": path, "error": None}

    @staticmethod
    def _check_path(path, extensions, must_exist=False):
        if not isinstance(path, (str, os.PathLike)):
            raise TypeError("file path must be a string")
        path = os.fspath(path)
        if not path:
            raise ValueError("file path must not be empty")
        ext = os.path.splitext(path)[1].lower()
        if ext not in extensions:
            raise ValueError(f"unsupported file extension '{ext}'; use one of {list(extensions)}")
        if must_exist and not os.path.isfile(path):
            raise OSError(f"file not found: {path}")
        return path
