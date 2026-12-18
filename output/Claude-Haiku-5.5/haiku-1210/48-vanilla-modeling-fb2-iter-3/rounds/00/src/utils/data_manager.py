"""Saving and loading mazes in .npy format with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from algorithms.common import validate_maze_matrix
from maze_validator import MazeValidator

METADATA_KEYS = ("algorithm_name", "size", "created_at", "extra_info")


class DataManager:
    """Persists maze matrices as .npy files with optional metadata.

    Metadata is written to a sidecar file `<name>.meta.json` next to the .npy
    file so that plain .npy arrays (for example evaluation inputs) stay loadable.
    """

    def __init__(self):
        self.save_path = None
        self.load_path = None

    @staticmethod
    def _npy_path(path):
        if not isinstance(path, str) or not path.strip():
            raise ValueError("path must be a non-empty string")
        return path if path.lower().endswith(".npy") else path + ".npy"

    @staticmethod
    def _metadata_path(npy_path):
        return os.path.splitext(npy_path)[0] + ".meta.json"

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and metadata.

        Returns a dict with keys: success, file_path, file_size, metadata_path, error.
        """
        try:
            grid = validate_maze_matrix(maze_matrix)
            path = self._npy_path(save_path)
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dictionary or None")

            rows, cols = grid.shape
            meta = {
                "algorithm_name": "unknown",
                "size": int(max(rows, cols)),
                "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "extra_info": {},
            }
            if metadata:
                for key, value in metadata.items():
                    if key in METADATA_KEYS:
                        meta[key] = value
                    else:
                        meta["extra_info"][key] = value
            if not isinstance(meta["extra_info"], dict):
                raise ValueError("metadata extra_info must be a dictionary")

            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            self.save_path = path
            np.save(path, grid)

            meta_path = self._metadata_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            return {
                "success": True,
                "file_path": path,
                "file_size": int(os.path.getsize(path)),
                "metadata_path": meta_path,
                "error": None,
            }
        except (ValueError, OSError, TypeError) as exc:
            return {
                "success": False,
                "file_path": None,
                "file_size": 0,
                "metadata_path": None,
                "error": str(exc),
            }

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata.

        Returns a dict with keys: success, maze_matrix, metadata, error.
        """
        if not isinstance(load_path, str) or not load_path.strip():
            return self._load_error("load path must be a non-empty string")
        if not load_path.lower().endswith(".npy"):
            return self._load_error("unsupported file format: expected a .npy file")
        if not os.path.isfile(load_path):
            return self._load_error(f"file not found: {load_path}")

        try:
            array = np.load(load_path, allow_pickle=False)
        except Exception as exc:
            return self._load_error(f"file is not a valid .npy file: {exc}")

        if not isinstance(array, np.ndarray):
            return self._load_error("file does not contain an array")
        if array.size == 0:
            return self._load_error("loaded maze matrix is empty")
        if array.ndim != 2:
            return self._load_error(f"loaded matrix must be 2-dimensional, got {array.ndim}")
        if not (np.issubdtype(array.dtype, np.integer) or np.issubdtype(array.dtype, np.floating)):
            return self._load_error(f"loaded matrix is non-numeric (dtype {array.dtype})")

        self.load_path = load_path
        metadata = self._read_metadata(load_path)
        return {"success": True, "maze_matrix": array, "metadata": metadata, "error": None}

    def validate_file(self, load_path, start_point=None, end_point=None):
        """Load a .npy maze and run MazeValidator on it.

        Returns a dict with keys: load_success, valid, error_messages, metadata, error.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {
                "load_success": False,
                "valid": False,
                "error_messages": [loaded["error"]],
                "metadata": {},
                "error": loaded["error"],
            }
        report = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        return {
            "load_success": True,
            "valid": report["valid"],
            "error_messages": report["error_messages"],
            "metadata": loaded["metadata"],
            "error": None,
        }

    def _read_metadata(self, npy_path):
        meta_path = self._metadata_path(npy_path)
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    @staticmethod
    def _load_error(message):
        return {"success": False, "maze_matrix": None, "metadata": {}, "error": message}
