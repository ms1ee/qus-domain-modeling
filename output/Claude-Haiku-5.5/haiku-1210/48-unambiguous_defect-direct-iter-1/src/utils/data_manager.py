"""Maze data persistence: save/load in .npy format with JSON metadata sidecars."""

import json
import os
import time

import numpy as np

from config import DEFAULT_SAVE_DIR, MAZE_FILE_EXTENSION, METADATA_SUFFIX
from maze_validator import MazeValidator


def _json_safe(value):
    """Recursively convert a value into JSON-serializable Python objects."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class DataManager:
    """Save, load and validate maze data."""

    def __init__(self, default_dir=DEFAULT_SAVE_DIR):
        self.default_dir = default_dir
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to ``save_path`` (.npy added if missing).

        A JSON sidecar file with the same base name and suffix METADATA_SUFFIX
        stores shape, cell counts, save time and the user metadata.

        Returns:
            dict with success (bool), path, metadata_path, message.
        """
        try:
            if not isinstance(save_path, str) or not save_path.strip():
                raise TypeError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dictionary or None")
            report = self._validator.check(maze_matrix, require_connected=False)
            if not report["valid"]:
                return self._failure(f"cannot save invalid maze: {report['message']}")

            path = save_path if save_path.endswith(MAZE_FILE_EXTENSION) else save_path + MAZE_FILE_EXTENSION
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            maze = np.asarray(maze_matrix, dtype=np.uint8)
            np.save(path, maze, allow_pickle=False)

            meta = {
                "format": "npy",
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "open_cells": int(np.sum(maze == 0)),
                "wall_cells": int(np.sum(maze == 1)),
                "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_metadata": _json_safe(metadata or {}),
            }
            meta_path = path[: -len(MAZE_FILE_EXTENSION)] + METADATA_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            return self._failure(str(exc))

        return {
            "success": True,
            "path": path,
            "metadata_path": meta_path,
            "message": "Maze saved successfully.",
        }

    def load_maze(self, load_path):
        """Load a maze saved by ``save_maze`` or any compatible .npy file.

        Only structural checks are applied here (numeric, 2D, values 0/1);
        connectivity is checked by ``validate_maze``.

        Returns:
            dict with success (bool), maze_matrix (uint8 ndarray or None),
            metadata (dict), message.
        """
        try:
            if not isinstance(load_path, str) or not load_path.strip():
                raise TypeError("load_path must be a non-empty string")
            path = load_path
            if not os.path.isfile(path) and os.path.isfile(path + MAZE_FILE_EXTENSION):
                path = path + MAZE_FILE_EXTENSION
            if not os.path.isfile(path):
                return self._load_failure(f"file not found: '{load_path}'")

            data = np.load(path, allow_pickle=False)
            if not isinstance(data, np.ndarray):
                return self._load_failure("file does not contain a single array")
            report = self._validator.check(data, require_connected=False)
            if not report["valid"]:
                return self._load_failure(f"loaded data is not a valid maze: {report['message']}")

            metadata = {}
            base = path[: -len(MAZE_FILE_EXTENSION)] if path.endswith(MAZE_FILE_EXTENSION) else path
            meta_path = base + METADATA_SUFFIX
            if os.path.isfile(meta_path):
                with open(meta_path, "r", encoding="utf-8") as handle:
                    metadata = json.load(handle)
        except (OSError, TypeError, ValueError) as exc:
            return self._load_failure(str(exc))

        return {
            "success": True,
            "maze_matrix": data.astype(np.uint8),
            "metadata": metadata,
            "message": f"Maze loaded from '{path}'.",
        }

    def validate_maze(self, maze_matrix, start_point=None, end_point=None):
        """Full validation (format, endpoints and connectivity).

        Returns:
            dict with valid (bool), errors (list[str]), message (str) and details.
        """
        return self._validator.validate(maze_matrix, start_point, end_point)

    @staticmethod
    def _failure(message):
        return {"success": False, "path": None, "metadata_path": None, "message": message}

    @staticmethod
    def _load_failure(message):
        return {"success": False, "maze_matrix": None, "metadata": {}, "message": message}
