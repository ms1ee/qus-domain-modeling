"""Maze persistence: .npy matrices with .json metadata sidecars."""

from __future__ import annotations

import datetime
import json
import os

import numpy as np

from algorithms.grid_utils import check_matrix
from maze_validator import MazeValidator


def _json_default(obj):
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


class DataManager:
    """Save and load mazes.

    The maze matrix is stored as a .npy file. Metadata is stored next to it in
    a .json file with the same base name.

    Attributes:
        save_path: default save path.
        load_path: default load path.
    """

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path or ""
        self.load_path = load_path or ""

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: maze matrix to save.
            save_path: destination (.npy suffix added if missing).
            metadata: optional dict; may contain algorithm and extra_info.

        Returns:
            dict with success, maze_path, metadata_path, error.
        """
        path = save_path or self.save_path
        if not path:
            return self._status(False, error="no save path given")
        arr, errors = check_matrix(maze_matrix)
        if errors:
            return self._status(False, error="; ".join(errors))
        if metadata is not None and not isinstance(metadata, dict):
            return self._status(False, error="metadata must be a dict or None")

        npy_path = path if path.endswith(".npy") else path + ".npy"
        meta_path = os.path.splitext(npy_path)[0] + ".json"
        meta_info = dict(metadata or {})
        rows, cols = arr.shape
        document = {
            "size": [rows, cols],
            "algorithm": str(meta_info.pop("algorithm", "unknown")),
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "extra_info": meta_info,
        }
        try:
            directory = os.path.dirname(os.path.abspath(npy_path))
            os.makedirs(directory, exist_ok=True)
            np.save(npy_path, arr)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(document, handle, indent=2, default=_json_default)
        except (OSError, TypeError, ValueError) as exc:
            return self._status(False, maze_path=npy_path, error=f"cannot save maze: {exc}")
        return {
            "success": True,
            "maze_path": npy_path,
            "metadata_path": meta_path,
            "error": None,
            "message": f"maze saved to {npy_path}",
        }

    def load_maze(self, load_path=None):
        """Load a maze matrix and metadata, then validate its structure.

        Connectivity problems do not make the load fail; they are reported in
        the validation entry and is_connected flag.

        Returns:
            dict with success, maze_matrix, metadata, is_connected, validation, error.
        """
        path = load_path or self.load_path
        if not path:
            return self._load_failure("no load path given")
        npy_path = path if path.endswith(".npy") else path + ".npy"
        if not os.path.isfile(npy_path):
            return self._load_failure(f"file not found: {npy_path}")
        try:
            raw = np.load(npy_path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return self._load_failure(f"cannot read maze file: {exc}")

        arr, errors = check_matrix(raw)
        if errors:
            return self._load_failure("invalid maze data: " + "; ".join(errors))

        metadata = {}
        meta_path = os.path.splitext(npy_path)[0] + ".json"
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded_meta = json.load(handle)
                if isinstance(loaded_meta, dict):
                    metadata = loaded_meta
            except (OSError, json.JSONDecodeError):
                metadata = {}

        validation = MazeValidator().validate(arr)
        return {
            "success": True,
            "maze_matrix": arr,
            "metadata": metadata,
            "is_connected": validation["is_connected"],
            "validation": validation,
            "error": None,
        }

    def validate_maze(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix with optional endpoints."""
        return MazeValidator().validate(maze_matrix, start_point, end_point)

    @staticmethod
    def _status(success, maze_path=None, error=None):
        return {
            "success": success,
            "maze_path": maze_path,
            "metadata_path": None,
            "error": error,
            "message": error if error else "",
        }

    @staticmethod
    def _load_failure(message):
        return {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "is_connected": None,
            "validation": None,
            "error": message,
        }
