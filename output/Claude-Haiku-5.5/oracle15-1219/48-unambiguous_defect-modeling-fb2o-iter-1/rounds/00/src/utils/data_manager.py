"""Saving, loading and validating maze data (.npy matrices with .json metadata sidecars)."""

import json
import os
from datetime import datetime

import numpy as np

from algorithms.base import coerce_grid
from config import MAZE_DATA_SUFFIX, METADATA_SUFFIX
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices as .npy files with optional .json metadata."""

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message}

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to a .npy file and its metadata to a .json sidecar.

        Args:
            maze_matrix: 2-D numeric array.
            save_path: destination path; the .npy suffix is added if missing.
            metadata: optional dict of extra information (may contain "algorithm").

        Returns:
            dict: success, error, saved_path, metadata_path.
        """
        try:
            grid = coerce_grid(maze_matrix)
            if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
                return self._failure("save_path must be a non-empty string path")
            if metadata is not None and not isinstance(metadata, dict):
                return self._failure("metadata must be a dict or None")

            path = os.fspath(save_path)
            if not path.lower().endswith(MAZE_DATA_SUFFIX):
                path += MAZE_DATA_SUFFIX
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            meta = dict(metadata) if metadata else {}
            info = {
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "algorithm": str(meta.get("algorithm", "unknown")),
                "size": int(max(grid.shape)),
                "custom_fields": meta,
            }

            np.save(path, grid)
            meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(info, handle, indent=2, default=str)

            return {"success": True, "error": None, "saved_path": path, "metadata_path": meta_path}
        except (TypeError, ValueError) as exc:
            return self._failure(f"invalid maze data: {exc}")
        except OSError as exc:
            return self._failure(f"could not write maze file: {exc}")

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata.

        Returns:
            dict: success, error, maze_matrix, metadata (dict), validation (MazeValidator result).
        """
        try:
            path = os.fspath(load_path)
        except TypeError:
            return self._failure("load_path must be a string path")
        if not os.path.isfile(path):
            return self._failure(f"file not found: {path}")
        if not path.lower().endswith(MAZE_DATA_SUFFIX):
            return self._failure(f"unsupported file format for {path}; expected {MAZE_DATA_SUFFIX}")
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:
            return self._failure(f"could not read maze file: {exc}")
        try:
            grid = coerce_grid(data)
        except (TypeError, ValueError) as exc:
            return self._failure(f"invalid maze data in file: {exc}")

        metadata = {}
        meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata = loaded
            except (OSError, ValueError):
                metadata = {}

        validation = MazeValidator().validate(grid)
        return {
            "success": True,
            "error": None,
            "maze_matrix": grid,
            "metadata": metadata,
            "validation": validation,
        }

    def validate_file(self, load_path):
        """Load a maze file and return only its validation result."""
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"valid": False, "errors": [loaded["error"]], "message": loaded["error"]}
        return loaded["validation"]
