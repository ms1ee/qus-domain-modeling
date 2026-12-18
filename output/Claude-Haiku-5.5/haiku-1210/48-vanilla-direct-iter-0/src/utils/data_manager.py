"""Save, load and validate maze data stored as numpy .npy files."""

import os
from datetime import datetime

import numpy as np

from algorithms.common import validate_grid
from config import MAZE_FILE_EXTENSION


class DataManager:
    """Persist maze matrices together with metadata in .npy files.

    The file holds a 0-d object array containing a dictionary with the
    maze matrix and metadata. Plain .npy files holding only a 2-D array can
    also be loaded. Loading uses allow_pickle=True, so only load trusted files.
    """

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to save_path (".npy" is appended when missing).

        Returns a dict with success, save_path, file_size and error.
        """
        try:
            grid = validate_grid(maze_matrix)
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dictionary or None")
            path = str(save_path)
            if not path.lower().endswith(MAZE_FILE_EXTENSION):
                path += MAZE_FILE_EXTENSION
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            meta = dict(metadata or {})
            meta.update(
                {
                    "shape": list(grid.shape),
                    "dtype": "uint8",
                    "format_version": 1,
                    "saved_at": datetime.now().isoformat(timespec="seconds"),
                    "path_cells": int((grid == 0).sum()),
                    "wall_cells": int((grid == 1).sum()),
                }
            )
            payload = np.empty((), dtype=object)
            payload[()] = {"maze_matrix": grid.astype(np.uint8), "metadata": meta}
            with open(path, "wb") as handle:
                np.save(handle, payload, allow_pickle=True)

            return {
                "success": True,
                "save_path": path,
                "file_size": os.path.getsize(path),
                "error": None,
            }
        except (TypeError, ValueError, OSError) as exc:
            return {"success": False, "save_path": None, "file_size": 0, "error": str(exc)}

    def load_maze(self, load_path):
        """Load and validate a maze from a .npy file.

        Returns a dict with success, maze_matrix (uint8 ndarray or None),
        metadata (dict) and error.
        """
        failure = {"success": False, "maze_matrix": None, "metadata": {}, "error": None}
        path = str(load_path)
        try:
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(MAZE_FILE_EXTENSION):
                raise ValueError(f"unsupported file format for {path}: expected a .npy file")
            raw = np.load(path, allow_pickle=True)
        except Exception as exc:  # file integrity problems must not crash the caller
            failure["error"] = f"could not read maze file: {exc}"
            return failure

        metadata = {}
        if (
            isinstance(raw, np.ndarray)
            and raw.dtype == object
            and raw.ndim == 0
            and isinstance(raw.item(), dict)
            and "maze_matrix" in raw.item()
        ):
            payload = raw.item()
            maze = payload["maze_matrix"]
            metadata = dict(payload.get("metadata") or {})
        else:
            maze = raw

        if not isinstance(maze, np.ndarray):
            failure["error"] = "file does not contain a numpy array maze matrix"
            return failure
        if maze.size == 0:
            failure["error"] = "maze matrix in file is empty"
            return failure
        if maze.ndim != 2:
            failure["error"] = f"maze matrix must be 2-dimensional, got shape {list(maze.shape)}"
            return failure
        if maze.dtype.kind not in "biu":
            failure["error"] = f"maze matrix contains non-numeric data (dtype {maze.dtype})"
            return failure
        if not np.isin(maze, (0, 1)).all():
            failure["error"] = "maze matrix contains values other than 0 and 1"
            return failure

        maze = maze.astype(np.uint8)
        metadata["shape"] = list(maze.shape)
        metadata["file_size"] = os.path.getsize(path)
        metadata["source_path"] = os.path.abspath(path)
        return {"success": True, "maze_matrix": maze, "metadata": metadata, "error": None}
