"""Saving, loading and validating maze data files (.npy with JSON metadata)."""

import datetime
import json
import os

import numpy as np

from algorithms.common import ensure_maze_array
from config import Config
from maze_validator import MazeValidator


class DataManager:
    """Stores maze matrices as .npy files with JSON metadata sidecars."""

    file_format = "npy"
    _METADATA_KEYS = ("algorithm", "createdAt", "properties")

    def __init__(self, save_path=None):
        self.save_path = save_path if save_path else Config.project_path("data", "mazes")

    def save(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: 2D maze matrix (0 = open, 1 = wall).
            save_path: target .npy file or directory (defaults to self.save_path).
            metadata: optional dict with algorithm, createdAt and properties.

        Returns:
            dict with success, path, metadata_path and message.
        """
        try:
            maze = ensure_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._save_failure(f"cannot save maze: {exc}")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dictionary")

        target = save_path if save_path else self.save_path
        if not target:
            return self._save_failure("no save path was provided")
        target = str(target)
        if os.path.isdir(target):
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(target, f"maze_{stamp}.npy")
        if not target.lower().endswith(".npy"):
            target += ".npy"

        meta_path = os.path.splitext(target)[0] + ".json"
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            np.save(target, maze)
            payload = self._build_metadata(maze, metadata)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, default=str)
        except OSError as exc:
            return self._save_failure(f"failed to write maze file: {exc}")
        return {
            "success": True,
            "path": target,
            "metadata_path": meta_path,
            "message": "maze saved successfully",
        }

    def load(self, load_path):
        """Load and integrity-check a .npy maze file.

        The integrity check verifies that the file is a readable, non-empty,
        two-dimensional numeric array. Value-range and connectivity checks are
        performed by MazeValidator.

        Returns:
            dict with success, maze_matrix, metadata and message.
        """
        result = {"success": False, "maze_matrix": None, "metadata": None, "message": ""}
        if load_path is None:
            result["message"] = "no load path was provided"
            return result
        path = str(load_path)
        if not os.path.isfile(path):
            result["message"] = f"file not found: {path}"
            return result
        if not path.lower().endswith(".npy"):
            result["message"] = "unsupported file format; expected a .npy file"
            return result
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["message"] = f"file is not a valid numpy file or is corrupted: {exc}"
            return result
        try:
            maze = self._check_integrity(data)
        except (TypeError, ValueError) as exc:
            result["message"] = f"integrity check failed: {exc}"
            return result

        result["maze_matrix"] = maze
        result["metadata"] = self._read_metadata(path, maze)
        result["success"] = True
        result["message"] = "maze loaded successfully"
        return result

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze file and run the maze validator on it.

        Returns:
            dict with success (loaded and valid), maze_matrix, metadata,
            message and validation (validator result or None).
        """
        loaded = self.load(load_path)
        if not loaded["success"]:
            return {
                "success": False,
                "maze_matrix": None,
                "metadata": None,
                "message": loaded["message"],
                "validation": None,
            }
        validation = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        return {
            "success": validation["valid"],
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
            "message": validation["message"],
            "validation": validation,
        }

    @staticmethod
    def _check_integrity(data):
        """Return the loaded array after structural checks (no value-range check)."""
        array = np.asarray(data)
        if array.size == 0:
            raise ValueError("maze matrix is empty")
        if array.ndim != 2:
            raise ValueError(f"maze matrix must be 2-dimensional, got {array.ndim} dimension(s)")
        if not (np.issubdtype(array.dtype, np.number) or np.issubdtype(array.dtype, np.bool_)):
            raise TypeError(f"maze matrix must contain numeric values, got dtype {array.dtype}")
        return array.copy()

    def _read_metadata(self, path, maze):
        default = self._build_metadata(maze, None)
        meta_path = os.path.splitext(path)[0] + ".json"
        if not os.path.isfile(meta_path):
            return default
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return default
        if not isinstance(stored, dict):
            return default
        return self._build_metadata(maze, stored)

    @staticmethod
    def _build_metadata(maze, metadata):
        metadata = metadata or {}
        properties = {}
        if isinstance(metadata.get("properties"), dict):
            properties.update(metadata["properties"])
        for key, value in metadata.items():
            if key not in DataManager._METADATA_KEYS:
                properties.setdefault(key, value)
        properties.setdefault("shape", list(maze.shape))
        properties.setdefault("dtype", str(maze.dtype))
        created = metadata.get("createdAt") or datetime.datetime.now().isoformat(
            timespec="seconds"
        )
        return {
            "algorithm": str(metadata.get("algorithm", "unknown")),
            "createdAt": str(created),
            "properties": properties,
        }

    @staticmethod
    def _save_failure(message):
        return {"success": False, "path": None, "metadata_path": None, "message": message}
