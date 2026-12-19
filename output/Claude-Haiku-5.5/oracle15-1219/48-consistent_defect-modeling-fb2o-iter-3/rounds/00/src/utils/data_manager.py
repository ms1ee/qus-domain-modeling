"""Saving and loading maze matrices in JSON and NumPy (.npy) formats."""

from __future__ import annotations

import json
import os

import numpy as np

from algorithms.common import ensure_maze
from config import SUPPORTED_SAVE_EXTENSIONS


class DataManager:
    """Persist and restore maze matrices.

    Only the maze matrix (plus structural fields such as shape and dtype for
    JSON) is stored; descriptive metadata is not saved or loaded.
    """

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path
        self.load_path = load_path

    def save_maze(self, maze_matrix, save_path=None):
        """Save a maze to a .json or .npy file.

        Returns a dict: success, file_size, save_path, message.
        """
        path = save_path if save_path is not None else self.save_path
        try:
            if not isinstance(path, str) or not path:
                raise ValueError("save_path must be a non-empty string")
            ext = os.path.splitext(path)[1].lower()
            if ext not in SUPPORTED_SAVE_EXTENSIONS:
                raise ValueError(
                    f"unsupported save format {ext!r}; use one of {SUPPORTED_SAVE_EXTENSIONS}"
                )
            maze = ensure_maze(maze_matrix)
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if ext == ".npy":
                np.save(path, maze)
            else:
                payload = {
                    "format": "maze-matrix",
                    "version": 1,
                    "shape": [int(maze.shape[0]), int(maze.shape[1])],
                    "dtype": str(maze.dtype),
                    "maze_matrix": maze.tolist(),
                }
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh)
            file_size = os.path.getsize(path)
            return {
                "success": True,
                "file_size": int(file_size),
                "save_path": path,
                "message": f"maze saved to {path} ({file_size} bytes)",
            }
        except (ValueError, TypeError, OSError) as exc:
            return {
                "success": False,
                "file_size": 0,
                "save_path": path,
                "message": str(exc),
            }

    def load_maze(self, load_path=None):
        """Load and validate a maze from a .npy (or .json) file.

        Returns a dict: success, maze_matrix, message.
        """
        path = load_path if load_path is not None else self.load_path
        try:
            if not isinstance(path, str) or not path:
                raise ValueError("load_path must be a non-empty string")
            if not os.path.isfile(path):
                raise ValueError(f"file not found: {path}")
            ext = os.path.splitext(path)[1].lower()
            if ext == ".npy":
                try:
                    data = np.load(path, allow_pickle=False)
                except (ValueError, OSError, EOFError) as exc:
                    raise ValueError(f"invalid .npy file: {exc}") from exc
            elif ext == ".json":
                try:
                    with open(path, "r", encoding="utf-8") as fh:
                        payload = json.load(fh)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"invalid JSON file: {exc}") from exc
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    raise ValueError("JSON file does not contain a 'maze_matrix' entry")
                data = np.array(payload["maze_matrix"])
                if data.size and np.issubdtype(data.dtype, np.integer):
                    data = data.astype(np.uint8)
            else:
                raise ValueError(f"unsupported load format {ext!r}; use .npy or .json")
            maze = ensure_maze(data)
            return {
                "success": True,
                "maze_matrix": maze,
                "message": f"maze loaded from {path}",
            }
        except (ValueError, TypeError, OSError) as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "message": str(exc),
            }
