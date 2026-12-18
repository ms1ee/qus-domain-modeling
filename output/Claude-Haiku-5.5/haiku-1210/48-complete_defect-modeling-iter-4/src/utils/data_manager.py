"""Saving and loading maze matrices (.npy) with JSON metadata sidecars."""

import json
import os
from datetime import datetime

import numpy as np

from maze_utils import validate_maze_matrix


class DataManager:
    """Persist maze matrices and their metadata.

    Each maze ``foo.npy`` is accompanied by ``foo.json`` holding metadata.

    Attributes:
        save_path: default save location.
        load_path: default load location.
    """

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path
        self.load_path = load_path

    @staticmethod
    def _metadata_path(npy_path):
        root, _ = os.path.splitext(npy_path)
        return root + ".json"

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix and optional metadata.

        Returns:
            dict with success, path, metadata_path, error.
        """
        path = save_path or self.save_path
        if not path or not isinstance(path, str):
            return {"success": False, "path": None, "metadata_path": None,
                    "error": "A valid string save_path is required."}
        arr, error = validate_maze_matrix(maze_matrix)
        if error:
            return {"success": False, "path": None, "metadata_path": None, "error": error}
        if metadata is not None and not isinstance(metadata, dict):
            return {"success": False, "path": None, "metadata_path": None,
                    "error": "metadata must be a dict or None."}
        if not path.lower().endswith(".npy"):
            path += ".npy"

        meta = dict(metadata or {})
        meta.update({
            "rows": int(arr.shape[0]),
            "columns": int(arr.shape[1]),
            "dtype": str(arr.dtype),
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        })
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr)
            meta_path = self._metadata_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except (OSError, ValueError) as exc:
            return {"success": False, "path": None, "metadata_path": None,
                    "error": f"Failed to save maze: {exc}"}
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load_maze(self, load_path=None):
        """Load a maze from a .npy file and parse its metadata.

        Returns:
            dict with success, maze_matrix, metadata, error. On failure
            maze_matrix is None.
        """
        path = load_path or self.load_path
        failure = {"success": False, "maze_matrix": None, "metadata": None}
        if not path or not isinstance(path, str):
            return {**failure, "error": "A valid string load_path is required."}
        if not os.path.exists(path):
            return {**failure, "error": f"File not found: {path}"}
        if not path.lower().endswith(".npy"):
            return {**failure, "error": "Unsupported file format; expected a .npy file."}
        try:
            raw = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return {**failure, "error": f"File is corrupted or not a valid .npy file: {exc}"}

        arr, error = validate_maze_matrix(raw)
        if error:
            return {**failure, "error": f"Invalid maze data: {error}"}

        meta = {"rows": int(arr.shape[0]), "columns": int(arr.shape[1]), "dtype": str(arr.dtype)}
        meta_path = self._metadata_path(path)
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    meta.update(stored)
            except (OSError, json.JSONDecodeError):
                pass  # metadata is optional; keep auto-parsed values
        return {"success": True, "maze_matrix": arr, "metadata": meta, "error": None}
