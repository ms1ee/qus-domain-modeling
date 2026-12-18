"""Saving and loading of maze data (.npy matrices with .json metadata)."""

import json
import os
import time

import numpy as np

from algorithms.common import check_maze_array
from config import METADATA_FILE_EXTENSION, MAZE_FILE_EXTENSION
from maze_validator import MazeValidator


def _json_default(obj):
    """Convert numpy and other values into JSON-serialisable objects."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


class DataManager:
    """Manages maze persistence and validation."""

    def __init__(self):
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to a .npy file with optional JSON metadata.

        Args:
            maze_matrix: maze matrix (0 path, 1 wall).
            save_path: destination path; ".npy" is appended if missing.
            metadata: optional dict stored next to the matrix as .json.

        Returns:
            dict with success, path, metadata_path and error.
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dictionary or None")
            grid, error = check_maze_array(maze_matrix)
            if error is not None:
                raise ValueError(error)

            path = save_path if save_path.lower().endswith(MAZE_FILE_EXTENSION) else save_path + MAZE_FILE_EXTENSION
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, grid, allow_pickle=False)

            meta = dict(metadata or {})
            meta["shape"] = [int(grid.shape[0]), int(grid.shape[1])]
            meta["format_version"] = 1
            meta["saved_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            meta_path = os.path.splitext(path)[0] + METADATA_FILE_EXTENSION
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)

            result.update(success=True, path=path, metadata_path=meta_path)
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata.

        The format is checked (numeric, two-dimensional, values 0/1) but
        connectivity is not enforced, so that invalid mazes can still be
        inspected with validate().

        Returns:
            dict with success, maze_matrix, metadata and error.
        """
        result = {"success": False, "maze_matrix": None, "metadata": None, "error": None}
        try:
            if not isinstance(load_path, str) or not load_path.strip():
                raise ValueError("load_path must be a non-empty string")
            if not os.path.isfile(load_path):
                raise FileNotFoundError(f"maze file not found: {load_path}")
            try:
                arr = np.load(load_path, allow_pickle=False)
            except ValueError as exc:
                raise ValueError(f"file is not a valid .npy array: {exc}") from exc
            grid, error = check_maze_array(arr)
            if error is not None:
                raise ValueError(error)

            metadata = {}
            meta_path = os.path.splitext(load_path)[0] + METADATA_FILE_EXTENSION
            if os.path.isfile(meta_path):
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if not isinstance(loaded, dict):
                    raise ValueError("metadata file must contain a JSON object")
                metadata = loaded

            result.update(success=True, maze_matrix=grid, metadata=metadata)
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze file and run full validation on it.

        Returns:
            dict with load status fields plus a 'validation' entry.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            loaded["validation"] = {"valid": False, "errors": [loaded["error"]], "error_message": loaded["error"]}
            return loaded
        loaded["validation"] = self._validator.validate(loaded["maze_matrix"], start_point, end_point)
        return loaded
