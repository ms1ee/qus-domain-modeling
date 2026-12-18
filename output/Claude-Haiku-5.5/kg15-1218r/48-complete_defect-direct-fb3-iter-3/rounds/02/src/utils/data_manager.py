"""Saving and loading maze matrices with JSON metadata sidecars."""

import json
import os
from datetime import datetime

import numpy as np

from config import PATH, WALL
from maze_validator import MazeValidator


class DataManager:
    """Persists mazes as .npy files with a .json metadata file next to them."""

    def __init__(self):
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Args:
            maze_matrix: numpy.ndarray or list of 0/1 values.
            save_path: target path; ".npy" is appended if missing.
            metadata: optional JSON-serialisable dict.

        Returns:
            dict with keys success, path, metadata_path, message.
        """
        result = {"success": False, "path": None, "metadata_path": None, "message": ""}
        validation = self._validator.validate_format(maze_matrix)
        if not validation["valid"]:
            result["message"] = f"cannot save invalid maze: {validation['message']}"
            return result
        if not isinstance(save_path, str) or not save_path.strip():
            result["message"] = "save_path must be a non-empty string"
            return result
        if metadata is not None and not isinstance(metadata, dict):
            result["message"] = "metadata must be a dict or None"
            return result

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        grid = np.asarray(maze_matrix, dtype=np.uint8)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, grid, allow_pickle=False)
        except OSError as exc:
            result["message"] = f"failed to write maze file '{path}': {exc}"
            return result

        meta = dict(metadata or {})
        meta.update({
            "shape": list(grid.shape),
            "dtype": "uint8",
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        })
        meta_path = os.path.splitext(path)[0] + ".json"
        try:
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            result["path"] = path
            result["message"] = f"maze saved but metadata could not be written: {exc}"
            return result

        result.update({
            "success": True,
            "path": path,
            "metadata_path": meta_path,
            "message": f"maze saved to '{path}'",
        })
        return result

    def load_maze(self, load_path):
        """Load a .npy maze and auto-parse its metadata.

        Returns:
            dict with keys success, status, maze_matrix (uint8 ndarray or None),
            metadata (dict), validation (dict with valid/errors), message.
            Status is one of: loaded, file_not_found, invalid_format,
            corrupted, invalid_maze, error.
        """
        result = {
            "success": False,
            "status": "error",
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
            "message": "",
        }
        if not isinstance(load_path, str) or not load_path.strip():
            result["message"] = "load_path must be a non-empty string"
            return result
        if not os.path.isfile(load_path):
            result["status"] = "file_not_found"
            result["message"] = f"file not found: '{load_path}'"
            return result
        if not load_path.lower().endswith(".npy"):
            result["status"] = "invalid_format"
            result["message"] = "only numpy (.npy) maze files are supported"
            return result
        try:
            data = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["status"] = "corrupted"
            result["message"] = f"file is corrupted or not a valid numpy file: {exc}"
            return result
        if not isinstance(data, np.ndarray):
            result["status"] = "invalid_format"
            result["message"] = "file does not contain a single numpy array"
            return result

        validation = self._validator.validate_format(data)
        if not validation["valid"]:
            result["status"] = "invalid_maze"
            result["message"] = f"invalid maze data: {validation['message']}"
            return result

        grid = data.astype(np.uint8)
        info = {
            "shape": list(grid.shape),
            "wall_count": int(np.count_nonzero(grid == WALL)),
            "open_count": int(np.count_nonzero(grid == PATH)),
        }
        sidecar = {}
        meta_path = os.path.splitext(load_path)[0] + ".json"
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    sidecar = loaded
            except (OSError, json.JSONDecodeError):
                sidecar = {}
        info.update(sidecar)

        full = self._validator.validate(grid)
        result.update({
            "success": True,
            "status": "loaded",
            "maze_matrix": grid,
            "metadata": info,
            "validation": {"valid": full["valid"], "errors": full["errors"]},
            "message": f"maze loaded from '{load_path}'",
        })
        return result
