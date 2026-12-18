"""Maze data persistence: JSON saving and numpy (.npy) loading."""

import json
import os

import numpy as np

from config import JSON_EXTENSION, NPY_EXTENSION
from utils.grid_utils import to_maze_array


class DataManager:
    """Save and load maze matrices. Metadata is not stored."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as JSON.

        Returns:
            dict with success (bool), save_path, file_size_bytes,
            file_size_kb and error (str or None).
        """
        try:
            maze = to_maze_array(maze_matrix)
            path = self._normalize_path(save_path, JSON_EXTENSION, (JSON_EXTENSION,))
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": maze.tolist()}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(path)
            return {
                "success": True,
                "save_path": path,
                "file_size_bytes": size,
                "file_size_kb": round(size / 1024.0, 3),
                "error": None,
            }
        except (ValueError, TypeError, OSError) as exc:
            return {
                "success": False,
                "save_path": save_path if isinstance(save_path, str) else None,
                "file_size_bytes": 0,
                "file_size_kb": 0.0,
                "error": f"failed to save maze: {exc}",
            }

    def load_maze(self, load_path):
        """Load and validate a maze matrix from a .npy (or .json) file.

        Returns:
            dict with success (bool), maze_matrix (ndarray or None),
            load_status (str) and error (str or None).
        """
        try:
            path = self._normalize_path(load_path, NPY_EXTENSION, (NPY_EXTENSION, JSON_EXTENSION))
            if not os.path.isfile(path):
                raise ValueError(f"file does not exist: {path}")
            if path.lower().endswith(NPY_EXTENSION):
                try:
                    raw = np.load(path, allow_pickle=False)
                except Exception as exc:
                    raise ValueError(f"invalid or corrupted .npy file: {exc}") from exc
            else:
                try:
                    with open(path, "r", encoding="utf-8") as handle:
                        payload = json.load(handle)
                    raw = np.asarray(payload["maze_matrix"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise ValueError(f"invalid or corrupted .json file: {exc}") from exc
            maze = to_maze_array(raw)
            return {
                "success": True,
                "maze_matrix": maze,
                "load_status": "loaded",
                "error": None,
            }
        except (ValueError, TypeError, OSError) as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "load_status": "failed",
                "error": f"failed to load maze: {exc}",
            }

    @staticmethod
    def _normalize_path(path, default_ext, allowed_exts):
        if not isinstance(path, (str, os.PathLike)):
            raise ValueError("file path must be a string or path-like object")
        path = os.fspath(path)
        if not path:
            raise ValueError("file path must not be empty")
        root, ext = os.path.splitext(path)
        if ext == "":
            path = root + default_ext
            ext = default_ext
        if ext.lower() not in allowed_exts:
            raise ValueError(
                f"unsupported file extension '{ext}'; allowed: {', '.join(allowed_exts)}"
            )
        return path
