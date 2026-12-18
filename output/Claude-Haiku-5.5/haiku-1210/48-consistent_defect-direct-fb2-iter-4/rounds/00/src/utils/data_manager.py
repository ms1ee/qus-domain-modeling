"""Saving and loading of maze matrices (JSON save, NPY load)."""

import json
import os
from typing import Any, Dict

import numpy as np

from algorithms.common import ensure_maze_array
from config import JSON_EXTENSION, NPY_EXTENSION
from maze_validator import MazeValidator


class DataManager:
    """Persist maze matrices and load them back with validation."""

    def save_maze(self, maze_matrix: Any, save_path: str) -> Dict[str, Any]:
        """Save a maze matrix as a ``.json`` file.

        Returns ``success``, ``path``, ``file_size_bytes``, ``file_size_kb``
        and ``error``. Only the matrix is stored (metadata is not saved).
        """
        if not isinstance(save_path, str) or not save_path.strip():
            return self._error("save_path must be a non-empty string")
        if not save_path.lower().endswith(JSON_EXTENSION):
            return self._error(f"save_path must end with {JSON_EXTENSION}: {save_path}")
        try:
            arr = ensure_maze_array(maze_matrix)
        except ValueError as exc:
            return self._error(str(exc))

        payload = {
            "maze_matrix": arr.tolist(),
            "shape": list(arr.shape),
            "dtype": str(arr.dtype),
        }
        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(save_path)
        except OSError as exc:
            return self._error(f"cannot write file {save_path}: {exc}")

        return {
            "success": True,
            "path": save_path,
            "file_size_bytes": size,
            "file_size_kb": round(size / 1024.0, 3),
            "error": None,
        }

    def load_json(self, load_path: str) -> Dict[str, Any]:
        """Load a maze matrix previously saved with :meth:`save_maze`."""
        if not isinstance(load_path, str) or not load_path.lower().endswith(JSON_EXTENSION):
            return self._error(f"load_path must be a {JSON_EXTENSION} file")
        if not os.path.isfile(load_path):
            return self._error(f"file not found: {load_path}")
        try:
            with open(load_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            matrix = np.asarray(payload["maze_matrix"], dtype=np.uint8)
            matrix = ensure_maze_array(matrix)
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            return self._error(f"invalid JSON maze file {load_path}: {exc}")
        return {"success": True, "maze_matrix": matrix, "error": None}

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a ``.npy`` maze file and validate its format and integrity.

        Returns ``success``, ``maze_matrix`` (numpy.ndarray or None), and
        ``error``. Connectivity is not required, so disconnected mazes such as
        ``evaluation/inputs/disconnected_maze.npy`` load successfully.
        """
        if not isinstance(load_path, str) or not load_path.lower().endswith(NPY_EXTENSION):
            return self._error(f"load_path must be a {NPY_EXTENSION} file")
        if not os.path.isfile(load_path):
            return self._error(f"file not found: {load_path}")
        try:
            data = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._error(f"corrupted or unreadable NPY file {load_path}: {exc}")
        if not isinstance(data, np.ndarray):
            return self._error(f"NPY file {load_path} does not contain a single array")

        result = MazeValidator().validate(data)
        if not result["valid"]:
            return self._error(f"invalid maze in {load_path}: {result['message']}")
        return {"success": True, "maze_matrix": data, "error": None}

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {"success": False, "error": message, "maze_matrix": None}
