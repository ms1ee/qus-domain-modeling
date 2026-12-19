"""Saving and loading mazes as .npy files with optional JSON metadata."""

import json
import os

import numpy as np

from config import METADATA_SUFFIX
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices in numpy binary format."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a valid maze to a .npy file.

        Args:
            maze_matrix: maze array (0 path, 1 wall).
            save_path: destination path; '.npy' is appended if missing.
            metadata: optional dict stored as a sidecar '<name>.meta.json'.

        Returns dict: saved (bool), path, metadata_path, message
        """
        if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
            return self._fail("save_path must be a non-empty string or path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._fail("metadata must be a dict or None")

        validation = MazeValidator().validate(maze_matrix)
        if not validation["valid"]:
            return self._fail("refusing to save invalid maze: " + validation["message"])

        path = os.fspath(save_path)
        if not path.endswith(".npy"):
            path += ".npy"
        directory = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(directory, exist_ok=True)
            np.save(path, np.asarray(maze_matrix).astype(np.uint8), allow_pickle=False)
        except OSError as exc:
            return self._fail(f"could not write '{path}': {exc}")

        meta_path = None
        if metadata is not None:
            meta_path = path[: -len(".npy")] + METADATA_SUFFIX
            try:
                with open(meta_path, "w", encoding="utf-8") as handle:
                    json.dump(metadata, handle, indent=2, default=str)
            except OSError as exc:
                return {
                    "saved": True,
                    "path": path,
                    "metadata_path": None,
                    "message": f"maze saved but metadata could not be written: {exc}",
                }

        return {
            "saved": True,
            "path": path,
            "metadata_path": meta_path,
            "message": f"maze saved to '{path}'",
        }

    def load_maze(self, load_path):
        """Load a maze from a .npy file.

        Returns dict: loaded (bool), maze_matrix, metadata (dict),
        validation (dict from MazeValidator), message
        """
        if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
            return self._load_fail("load_path must be a non-empty string or path")
        path = os.fspath(load_path)
        if not os.path.exists(path) and os.path.exists(path + ".npy"):
            path = path + ".npy"
        if not os.path.isfile(path):
            return self._load_fail(f"file not found: '{path}'")

        try:
            arr = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return self._load_fail(f"could not read '{path}' as a numpy array: {exc}")
        if not isinstance(arr, np.ndarray):
            return self._load_fail(f"'{path}' does not contain a numpy array")

        metadata = {}
        meta_path = path[: -len(".npy")] + METADATA_SUFFIX if path.endswith(".npy") else None
        if meta_path and os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded_meta = json.load(handle)
                if isinstance(loaded_meta, dict):
                    metadata = loaded_meta
            except (OSError, json.JSONDecodeError):
                metadata = {}

        validation = MazeValidator().validate(arr)
        return {
            "loaded": True,
            "maze_matrix": arr,
            "metadata": metadata,
            "validation": validation,
            "message": f"loaded '{path}'; validation: {validation['message']}",
        }

    @staticmethod
    def _fail(message):
        return {"saved": False, "path": None, "metadata_path": None, "message": message}

    @staticmethod
    def _load_fail(message):
        return {
            "loaded": False,
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
            "message": message,
        }
