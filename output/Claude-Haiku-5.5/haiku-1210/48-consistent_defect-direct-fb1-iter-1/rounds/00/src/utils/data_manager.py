"""Maze persistence: JSON export and validated NumPy (.npy) import."""

import json
import os
from pathlib import Path
from typing import Any, Dict

import numpy as np

from algorithms.common import prepare_maze
from config import JSON_EXTENSION, NPY_EXTENSION


class DataManager:
    """Save mazes as JSON and load validated mazes from .npy files."""

    def save_maze(self, maze_matrix, save_path) -> Dict[str, Any]:
        """Save a maze matrix to a .json file (metadata is not stored).

        Returns:
            dict with success, message, file_path and file_size_bytes.
        """
        result: Dict[str, Any] = {
            "success": False,
            "message": "",
            "file_path": None,
            "file_size_bytes": 0,
        }
        try:
            if not isinstance(save_path, (str, os.PathLike)):
                raise TypeError("save_path must be a string or path-like object")
            path = Path(save_path)
            if path.suffix.lower() != JSON_EXTENSION:
                raise ValueError(
                    f"save_path must end with '{JSON_EXTENSION}', got '{path.suffix or '(none)'}'"
                )
            maze = prepare_maze(maze_matrix)
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"maze_matrix": maze.tolist()}
            with path.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = path.stat().st_size
            result.update({
                "success": True,
                "file_path": str(path),
                "file_size_bytes": int(size),
                "message": f"Maze saved to {path} ({size} bytes)",
            })
        except (OSError, TypeError, ValueError) as exc:
            result["message"] = f"Failed to save maze: {exc}"
        return result

    def load_maze(self, load_path) -> Dict[str, Any]:
        """Load and validate a maze from a .npy file.

        Returns:
            dict with success, message and maze_matrix (uint8 ndarray or None).
        """
        result: Dict[str, Any] = {"success": False, "message": "", "maze_matrix": None}
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                raise TypeError("load_path must be a string or path-like object")
            path = Path(load_path)
            if path.suffix.lower() != NPY_EXTENSION:
                raise ValueError(
                    f"load_path must end with '{NPY_EXTENSION}', got '{path.suffix or '(none)'}'"
                )
            if not path.is_file():
                raise FileNotFoundError(f"file not found: {path}")
            try:
                data = np.load(path, allow_pickle=False)
            except (OSError, ValueError, EOFError) as exc:
                raise ValueError(f"file is not a valid .npy file or is corrupted: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array")
            maze = prepare_maze(data)
            result.update({
                "success": True,
                "maze_matrix": maze,
                "message": f"Loaded maze of shape {maze.shape} from {path}",
            })
        except (OSError, TypeError, ValueError) as exc:
            result["message"] = f"Failed to load maze: {exc}"
        return result
