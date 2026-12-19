"""Saving (JSON) and loading (NumPy .npy) of maze matrices."""

import json
import os
from pathlib import Path

import numpy as np

from algorithms.grid_utils import validate_maze_array


class DataManager:
    """Persists maze matrices to JSON and loads them from .npy files."""

    JSON_EXTENSION = ".json"
    NPY_EXTENSION = ".npy"

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as JSON.

        Metadata (beyond the matrix shape needed to restore it) is not saved.

        Returns:
            dict with success, path, file_size_bytes, file_size_kb and message.
        """
        try:
            maze = validate_maze_array(maze_matrix)
            path = self._prepare_save_path(save_path)
            payload = {
                "maze_matrix": maze.astype(int).tolist(),
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
            }
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(path)
            return {
                "success": True,
                "path": str(path),
                "file_size_bytes": size,
                "file_size_kb": round(size / 1024.0, 3),
                "message": f"Maze saved to {path} ({size} bytes).",
            }
        except (TypeError, ValueError, OSError) as exc:
            return {
                "success": False,
                "path": None,
                "file_size_bytes": 0,
                "file_size_kb": 0.0,
                "message": f"Save failed: {exc}",
            }

    def load_maze(self, load_path):
        """Load and validate a maze from a .npy file.

        Metadata is not loaded.

        Returns:
            dict with success, maze_matrix, status ("loaded" or "failed") and message.
        """
        try:
            if isinstance(load_path, bool) or not isinstance(
                load_path, (str, os.PathLike)
            ):
                raise TypeError("load_path must be a string or path-like object")
            path = Path(load_path)
            if path.suffix.lower() != self.NPY_EXTENSION:
                raise ValueError(
                    f"unsupported file format '{path.suffix}': only .npy files can be loaded"
                )
            if not path.is_file():
                raise ValueError(f"file not found: {path}")
            try:
                data = np.load(path, allow_pickle=False)
            except (OSError, ValueError, EOFError) as exc:
                raise ValueError(
                    f"file is not a valid .npy file or is corrupted: {exc}"
                ) from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array")
            maze = validate_maze_array(data)
            return {
                "success": True,
                "maze_matrix": maze,
                "status": "loaded",
                "message": f"Maze loaded from {path} with shape {maze.shape}.",
            }
        except (TypeError, ValueError, OSError) as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "status": "failed",
                "message": f"Load failed: {exc}",
            }

    def _prepare_save_path(self, save_path):
        if isinstance(save_path, bool) or not isinstance(save_path, (str, os.PathLike)):
            raise TypeError("save_path must be a string or path-like object")
        path = Path(save_path)
        if path.name in ("", "."):
            raise ValueError("save_path must include a file name")
        if path.suffix == "":
            path = path.with_suffix(self.JSON_EXTENSION)
        elif path.suffix.lower() != self.JSON_EXTENSION:
            raise ValueError(
                f"unsupported file format '{path.suffix}': saving supports .json only"
            )
        return path
