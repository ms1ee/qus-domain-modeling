"""Saving and loading of maze matrices with JSON metadata sidecars."""

import json
import os
from datetime import datetime

import numpy as np

from maze_validator import MazeValidator


def _json_default(value):
    """Convert numpy and other non-JSON types to serializable values."""
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    return str(value)


class DataManager:
    """Manages maze persistence in .npy format.

    Relative paths are resolved against ``base_directory``. Metadata is
    stored in a sidecar file named ``<stem>_meta.json``.
    """

    def __init__(self, base_directory=None):
        if base_directory is None:
            base_directory = os.path.join(os.getcwd(), "data")
        if not isinstance(base_directory, str):
            raise TypeError("base_directory must be a string")
        self.base_directory = os.path.abspath(base_directory)

    def _resolve_path(self, path):
        expanded = os.path.expanduser(path)
        if os.path.isabs(expanded):
            return expanded
        return os.path.join(self.base_directory, expanded)

    @staticmethod
    def _metadata_path(npy_path):
        root, _ = os.path.splitext(npy_path)
        return root + "_meta.json"

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: numpy.ndarray with 0/1 values.
            save_path: destination path (".npy" is appended if missing).
            metadata: optional dict (e.g. algorithm, generation_time).

        Returns:
            dict with success, path, metadata_path, metadata and error.
        """
        if not isinstance(save_path, str) or not save_path.strip():
            return self._save_failure("save_path must be a non-empty string.")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dict or None.")
        errors = MazeValidator.check_format(maze_matrix)
        if errors:
            return self._save_failure(" ".join(errors))

        maze = np.asarray(maze_matrix).astype(np.uint8)
        path = self._resolve_path(save_path)
        if not path.lower().endswith(".npy"):
            path += ".npy"

        meta = {
            "size": list(maze.shape),
            "algorithm": "unknown",
            "generation_time": None,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        if metadata:
            meta.update(metadata)
        meta["size"] = list(maze.shape)

        try:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            meta_path = self._metadata_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
        except OSError as exc:
            return self._save_failure(f"Failed to save maze: {exc}")

        return {
            "success": True,
            "path": path,
            "metadata_path": meta_path,
            "metadata": meta,
            "error": None,
        }

    def load_maze(self, load_path):
        """Load a .npy maze and parse its metadata.

        Returns:
            dict with maze_matrix (ndarray or None), status
            ("success" or an error code), error (str or None) and metadata (dict).
        """
        if not isinstance(load_path, str) or not load_path.strip():
            return self._load_failure("invalid_path", "load_path must be a non-empty string.")
        path = self._resolve_path(load_path)
        if not os.path.isfile(path):
            return self._load_failure("file_not_found", f"File not found: {path}")
        if not path.lower().endswith(".npy"):
            return self._load_failure(
                "invalid_format", "Only .npy files are supported for maze loading."
            )
        try:
            maze = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_failure("corrupted_file", f"Could not read file: {exc}")
        if not isinstance(maze, np.ndarray):
            if hasattr(maze, "close"):
                maze.close()
            return self._load_failure(
                "invalid_format", "File does not contain a single numpy array."
            )

        errors = MazeValidator.check_format(maze)
        if errors:
            return self._load_failure("invalid_maze", " ".join(errors))

        metadata = self._read_metadata(path)
        metadata.setdefault("size", list(maze.shape))
        metadata["size"] = list(maze.shape)
        return {
            "maze_matrix": maze,
            "status": "success",
            "error": None,
            "metadata": metadata,
        }

    def validate_file(self, load_path, start_point=None, end_point=None, strict_mode=False):
        """Load a maze file and validate it.

        Returns:
            dict with status, valid, error_messages, maze_matrix and metadata.
        """
        loaded = self.load_maze(load_path)
        if loaded["status"] != "success":
            return {
                "status": "failure",
                "valid": False,
                "error_messages": [loaded["error"]],
                "maze_matrix": None,
                "metadata": {},
            }
        validation = MazeValidator(strict_mode=strict_mode).validate(
            loaded["maze_matrix"], start_point, end_point
        )
        return {
            "status": validation["status"],
            "valid": validation["valid"],
            "error_messages": validation["error_messages"],
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
        }

    def _read_metadata(self, npy_path):
        meta_path = self._metadata_path(npy_path)
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _save_failure(message):
        return {
            "success": False,
            "path": None,
            "metadata_path": None,
            "metadata": None,
            "error": message,
        }

    @staticmethod
    def _load_failure(status, message):
        return {
            "maze_matrix": None,
            "status": status,
            "error": message,
            "metadata": {},
        }
