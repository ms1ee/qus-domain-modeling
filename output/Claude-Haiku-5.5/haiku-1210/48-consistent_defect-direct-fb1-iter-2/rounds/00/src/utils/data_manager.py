"""Saving and loading of maze matrices."""

import json
import os
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator


def _fail(message: str, **extra: Any) -> Dict[str, Any]:
    result = {"success": False, "error": message, "message": message}
    result.update(extra)
    return result


class DataManager:
    """Persists maze matrices. Metadata is intentionally not saved."""

    def save_maze(self, maze_matrix: Any, save_path: Any) -> Dict[str, Any]:
        """Save a maze matrix as a JSON file.

        Returns:
            dict with success, error, save_path, file_size_bytes and message.
        """
        if not isinstance(save_path, (str, os.PathLike)):
            return _fail("save_path must be a string or path-like object")
        path = os.fspath(save_path)
        if not path.lower().endswith(".json"):
            return _fail(f"save_path must end with .json, got '{path}'")

        validation = MazeValidator().validate(maze_matrix)
        if not validation["valid"]:
            return _fail(f"Cannot save invalid maze: {validation['message']}")

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": np.asarray(maze_matrix).tolist()}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(path)
        except (OSError, TypeError, ValueError) as exc:
            return _fail(f"Failed to save maze: {exc}")

        return {
            "success": True,
            "error": None,
            "save_path": path,
            "file_size_bytes": size,
            "message": f"Maze saved to {path} ({size} bytes)",
        }

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load and validate a maze stored in .npy format.

        Returns:
            dict with success, error, maze_matrix (or None) and message.
            Metadata is not loaded.
        """
        if not isinstance(load_path, (str, os.PathLike)):
            return _fail("load_path must be a string or path-like object", maze_matrix=None)
        path = os.fspath(load_path)
        if not path.lower().endswith(".npy"):
            return _fail(f"Unsupported file format for '{path}'; expected .npy", maze_matrix=None)
        if not os.path.isfile(path):
            return _fail(f"File not found: '{path}'", maze_matrix=None)

        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return _fail(f"File is corrupted or not a valid .npy file: {exc}", maze_matrix=None)

        if not isinstance(data, np.ndarray):
            return _fail("File does not contain a single array", maze_matrix=None)

        validation = MazeValidator().validate(data)
        if not validation["valid"]:
            return _fail(f"Invalid maze data: {validation['message']}", maze_matrix=None)

        return {
            "success": True,
            "error": None,
            "maze_matrix": data,
            "message": f"Loaded maze of shape {data.shape} from {path}",
        }

    def load_and_validate(
        self,
        load_path: Any,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Load a .npy maze and check start/end reachability.

        Returns:
            dict with load status plus a 'validation' entry from MazeValidator.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            loaded["validation"] = None
            return loaded
        validation = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        loaded["validation"] = validation
        loaded["success"] = validation["valid"]
        if not validation["valid"]:
            loaded["error"] = validation["message"]
        return loaded

    def load_json(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze previously saved with save_maze (.json)."""
        if not isinstance(load_path, (str, os.PathLike)):
            return _fail("load_path must be a string or path-like object", maze_matrix=None)
        path = os.fspath(load_path)
        if not path.lower().endswith(".json"):
            return _fail(f"Unsupported file format for '{path}'; expected .json", maze_matrix=None)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            matrix = np.asarray(payload["maze_matrix"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return _fail(f"Failed to load JSON maze: {exc}", maze_matrix=None)
        validation = MazeValidator().validate(matrix)
        if not validation["valid"]:
            return _fail(f"Invalid maze data: {validation['message']}", maze_matrix=None)
        return {
            "success": True,
            "error": None,
            "maze_matrix": matrix,
            "message": f"Loaded maze of shape {matrix.shape} from {path}",
        }
