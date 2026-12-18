"""Saving and loading mazes as .npy files with JSON metadata sidecars."""
import json
import os
from datetime import datetime

import numpy as np

from algorithms.common import to_maze_array
from maze_validator import MazeValidator

META_SUFFIX = ".meta.json"


def _json_default(obj):
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


class DataManager:
    """Persists maze matrices (.npy) with metadata (.meta.json)."""

    def __init__(self, base_directory="data"):
        """Create a data manager.

        Args:
            base_directory: Directory used for bare file names without a
                directory component when saving.
        """
        self.base_directory = str(base_directory)

    def _resolve_save_path(self, save_path):
        path = save_path
        if os.path.dirname(path) == "" and not os.path.isabs(path):
            path = os.path.join(self.base_directory, path)
        if not path.endswith(".npy"):
            path += ".npy"
        return path

    @staticmethod
    def _meta_path(npy_path):
        return os.path.splitext(npy_path)[0] + META_SUFFIX

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: Maze as numpy array (0/1 values).
            save_path: Destination path (.npy appended if missing).
            metadata: Optional dict of extra metadata.

        Returns:
            Dict with success, path, metadata_path, metadata and error.
        """
        try:
            arr = to_maze_array(maze_matrix)
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            path = self._resolve_save_path(save_path)
            meta = dict(metadata or {})
            meta.update({
                "rows": int(arr.shape[0]),
                "columns": int(arr.shape[1]),
                "open_cells": int(np.count_nonzero(arr == 0)),
                "wall_cells": int(np.count_nonzero(arr == 1)),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            })
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr)
            meta_path = self._meta_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
            return {
                "success": True,
                "path": path,
                "metadata_path": meta_path,
                "metadata": meta,
                "error": None,
            }
        except (ValueError, OSError, TypeError) as exc:
            return {
                "success": False,
                "path": None,
                "metadata_path": None,
                "metadata": None,
                "error": f"failed to save maze: {exc}",
            }

    def load_maze(self, load_path):
        """Load and validate a maze from a .npy file.

        Returns:
            Dict with success, maze_matrix (numpy array or None), metadata
            (auto-parsed), status ("success" or "failed") and error.
        """
        fail = {"success": False, "status": "failed", "maze_matrix": None,
                "metadata": None}
        try:
            if not isinstance(load_path, str) or not load_path.strip():
                return {**fail, "error": "load_path must be a non-empty string"}
            if not os.path.isfile(load_path):
                return {**fail, "error": f"file not found: '{load_path}'"}
            if not load_path.endswith(".npy"):
                return {**fail, "error": "unsupported file format: only .npy files can be loaded"}
            try:
                raw = np.load(load_path, allow_pickle=False)
            except (OSError, ValueError, EOFError) as exc:
                return {**fail, "error": f"file is corrupted or not a valid .npy file: {exc}"}

            validation = MazeValidator(check_connectivity=False).validate(raw)
            if not validation["valid"]:
                return {**fail, "error": "invalid maze data: " + "; ".join(validation["error_messages"])}
            arr = to_maze_array(raw)

            metadata = {}
            meta_path = self._meta_path(load_path)
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        loaded_meta = json.load(handle)
                    if isinstance(loaded_meta, dict):
                        metadata.update(loaded_meta)
                except (OSError, json.JSONDecodeError):
                    metadata["metadata_error"] = "metadata sidecar could not be parsed"
            metadata.update({
                "rows": int(arr.shape[0]),
                "columns": int(arr.shape[1]),
                "open_cells": int(np.count_nonzero(arr == 0)),
                "wall_cells": int(np.count_nonzero(arr == 1)),
            })
            return {
                "success": True,
                "status": "success",
                "maze_matrix": arr,
                "metadata": metadata,
                "error": None,
            }
        except (ValueError, OSError, TypeError) as exc:
            return {**fail, "error": f"failed to load maze: {exc}"}
