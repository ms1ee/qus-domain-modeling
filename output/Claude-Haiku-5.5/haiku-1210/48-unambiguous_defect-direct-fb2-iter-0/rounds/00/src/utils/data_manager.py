"""Saving and loading mazes as .npy files with optional JSON metadata."""

import json
import os
import time

import numpy as np

from maze_validator import MazeValidator

META_SUFFIX = ".meta.json"


def _json_default(obj):
    """Convert numpy and other non-JSON types for serialisation."""
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


class DataManager:
    """Stores maze matrices in .npy format with a sidecar .meta.json file."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to ``save_path`` (a .npy file is appended if missing).

        Returns:
            dict with success (bool), path, metadata_path, error (str or None).
        """
        try:
            if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
                return self._failure("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                return self._failure("metadata must be a dict or None")
            report = MazeValidator().validate_structure(maze_matrix)
            if not report["valid"]:
                return self._failure(f"cannot save invalid maze: {report['error_message']}")

            maze = np.asarray(maze_matrix, dtype=np.uint8)
            path = str(save_path)
            if not path.endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze, allow_pickle=False)

            meta_path = path[: -len(".npy")] + META_SUFFIX
            meta = {
                "format": "npy",
                "shape": list(maze.shape),
                "wall_cells": int(np.sum(maze == 1)),
                "path_cells": int(np.sum(maze == 0)),
                "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            if metadata:
                meta.update(metadata)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
            return {"success": True, "path": path, "metadata_path": meta_path, "error": None}
        except (OSError, TypeError, ValueError) as exc:
            return self._failure(f"failed to save maze: {exc}")

    def load_maze(self, load_path):
        """Load a maze from a .npy file.

        Returns:
            dict with success (bool), maze_matrix (uint8 ndarray or None),
            metadata (dict), validation (dict from MazeValidator.validate),
            error (str or None).
        """
        if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
            return self._load_failure("load_path must be a non-empty string")
        path = str(load_path)
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        if not path.endswith(".npy"):
            return self._load_failure("unsupported file format; expected a .npy file")
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return self._load_failure(f"failed to read {path}: {exc}")

        structure = MazeValidator().validate_structure(data)
        if not structure["valid"]:
            return self._load_failure(f"loaded data is not a valid maze: {structure['error_message']}")
        maze = np.asarray(data, dtype=np.uint8)

        metadata = {}
        meta_path = path[: -len(".npy")] + META_SUFFIX
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata = loaded
            except (OSError, json.JSONDecodeError):
                metadata = {}

        return {
            "success": True,
            "maze_matrix": maze,
            "metadata": metadata,
            "validation": MazeValidator().validate(maze),
            "error": None,
        }

    @staticmethod
    def _failure(message):
        return {"success": False, "path": None, "metadata_path": None, "error": message}

    @staticmethod
    def _load_failure(message):
        return {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
            "error": message,
        }
