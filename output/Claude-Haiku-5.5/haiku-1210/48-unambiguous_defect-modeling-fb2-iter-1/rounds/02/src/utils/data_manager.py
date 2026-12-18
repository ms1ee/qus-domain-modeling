"""Saving and loading mazes as .npy files with JSON metadata sidecars."""

import json
import os
from datetime import datetime

import numpy as np

from algorithms.common import check_maze_format
from maze_validator import MazeValidator


class DataManager:
    """Stores mazes in .npy format. Metadata is written to a .json file with the same base name."""

    def __init__(self):
        self.save_path = None
        self.load_path = None
        self.validator = MazeValidator()

    @staticmethod
    def _npy_path(path):
        return path if path.lower().endswith(".npy") else path + ".npy"

    @staticmethod
    def _meta_path(npy_path):
        return os.path.splitext(npy_path)[0] + ".json"

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and its metadata.

        Returns dict with success, path, metadata_path, error.
        """
        if not isinstance(save_path, str) or not save_path.strip():
            return self._save_error("save_path must be a non-empty string")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_error("metadata must be a dict or None")

        arr, error = check_maze_format(maze_matrix)
        if error:
            return self._save_error(error)

        path = self._npy_path(save_path)
        directory = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr.astype(np.uint8), allow_pickle=False)
            record = {
                "properties": dict(metadata) if metadata else {},
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "shape": [int(v) for v in arr.shape],
                "dtype": "uint8",
            }
            meta_path = self._meta_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, default=str)
        except OSError as exc:
            return self._save_error(f"failed to save maze: {exc}")

        self.save_path = path
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load_maze(self, load_path):
        """Load a maze matrix and metadata.

        Returns dict with success, maze_matrix, metadata, error.
        """
        if not isinstance(load_path, str) or not load_path.strip():
            return self._load_error("load_path must be a non-empty string")
        if not os.path.isfile(load_path):
            return self._load_error(f"file not found: {load_path}")
        try:
            data = np.load(load_path, allow_pickle=False)
        except Exception as exc:  # numpy may raise OSError, ValueError, EOFError, ...
            return self._load_error(f"failed to read .npy file: {exc}")
        if not isinstance(data, np.ndarray):
            return self._load_error("file does not contain a single numpy array")

        arr, error = check_maze_format(data)
        if error:
            return self._load_error(error)

        metadata = {}
        meta_path = self._meta_path(load_path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata = loaded
            except (OSError, json.JSONDecodeError):
                metadata = {}

        self.load_path = load_path
        return {
            "success": True,
            "maze_matrix": arr.astype(np.uint8),
            "metadata": metadata,
            "error": None,
        }

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze and run full validation (format, connectivity, endpoints).

        Returns dict with load fields plus validation (valid, errors).
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {**loaded, "valid": False, "errors": [loaded["error"]]}
        validation = self.validator.validate(loaded["maze_matrix"], start_point, end_point)
        return {
            **loaded,
            "valid": validation["valid"],
            "errors": validation["errors"],
        }

    @staticmethod
    def _save_error(message):
        return {"success": False, "path": None, "metadata_path": None, "error": message}

    @staticmethod
    def _load_error(message):
        return {"success": False, "maze_matrix": None, "metadata": None, "error": message}
