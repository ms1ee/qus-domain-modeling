"""Saving and loading of maze matrices."""

from __future__ import annotations

import json
import os

import numpy as np

from algorithms.grid_utils import validate_maze_matrix


class DataManager:
    """Saves mazes as JSON and loads mazes from .npy files."""

    JSON_EXTENSION = ".json"
    NPY_EXTENSION = ".npy"

    def __init__(self) -> None:
        self.save_path = None
        self.load_path = None

    def save_maze(self, maze_matrix, save_path) -> dict:
        """Save a maze matrix as a .json file.

        Returns: success, file_path, file_size (bytes), error.
        """
        result = {"success": False, "file_path": None, "file_size": 0, "error": None}
        try:
            maze = validate_maze_matrix(maze_matrix)
            path = os.fspath(save_path)
            if not isinstance(path, str):
                raise TypeError("save_path must be a string path")
            if os.path.splitext(path)[1].lower() != self.JSON_EXTENSION:
                raise ValueError("save_path must end with '.json'")
            payload = {
                "format": "maze-matrix",
                "version": 1,
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "maze_matrix": maze.astype(int).tolist(),
            }
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            self.save_path = os.path.abspath(path)
            result.update(
                success=True,
                file_path=self.save_path,
                file_size=os.path.getsize(path),
            )
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def save_npy(self, maze_matrix, save_path) -> dict:
        """Save a maze matrix as a .npy file (companion to load_maze)."""
        result = {"success": False, "file_path": None, "file_size": 0, "error": None}
        try:
            maze = validate_maze_matrix(maze_matrix)
            path = os.fspath(save_path)
            if not isinstance(path, str):
                raise TypeError("save_path must be a string path")
            if os.path.splitext(path)[1].lower() != self.NPY_EXTENSION:
                raise ValueError("save_path must end with '.npy'")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze)
            result.update(
                success=True,
                file_path=os.path.abspath(path),
                file_size=os.path.getsize(path),
            )
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path) -> dict:
        """Load and validate a maze stored as a .npy file.

        Returns: success, maze_matrix, error. Metadata is not loaded.
        """
        result = {"success": False, "maze_matrix": None, "error": None}
        try:
            path = os.fspath(load_path)
            if not isinstance(path, str):
                raise TypeError("load_path must be a string path")
            if os.path.splitext(path)[1].lower() != self.NPY_EXTENSION:
                raise ValueError(f"unsupported file format for '{path}'; expected a .npy file")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: '{path}'")
            if os.path.getsize(path) == 0:
                raise ValueError(f"file '{path}' is empty")
            try:
                data = np.load(path, allow_pickle=False)
            except (ValueError, OSError, EOFError) as exc:
                raise ValueError(f"corrupted or unreadable .npy file '{path}': {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError(f"file '{path}' does not contain a single array")
            maze = validate_maze_matrix(data)
            self.load_path = os.path.abspath(path)
            result.update(success=True, maze_matrix=maze)
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result
