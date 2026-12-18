"""Saving, loading and validating maze data in numpy (.npy) format."""

import os
import time

import numpy as np

from common import check_maze_format
from maze_validator import MazeValidator

FORMAT_VERSION = 1


class DataManager:
    """Handles maze persistence using .npy files with embedded metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and metadata to a .npy file.

        Returns:
            dict with success, path, file_size_bytes, error.
        """
        failure = {"success": False, "path": None, "file_size_bytes": 0}
        errors = check_maze_format(maze_matrix)
        if errors:
            return {**failure, "error": "; ".join(errors)}
        if not isinstance(save_path, str) or not save_path.strip():
            return {**failure, "error": "save_path must be a non-empty string"}
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            return {**failure, "error": "metadata must be a dictionary or None"}

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {
                "format_version": FORMAT_VERSION,
                "maze_matrix": np.asarray(maze_matrix, dtype=np.uint8),
                "metadata": dict(metadata),
                "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            container = np.empty((), dtype=object)
            container[()] = payload
            np.save(path, container, allow_pickle=True)
            size = os.path.getsize(path)
        except Exception as exc:  # noqa: BLE001 - report any IO/serialization failure
            return {**failure, "error": f"failed to save maze: {exc}"}

        return {"success": True, "path": path, "file_size_bytes": int(size), "error": None}

    def load_maze(self, load_path):
        """Load a maze from a .npy file and parse its metadata.

        Accepts files written by save_maze as well as plain numpy arrays.

        Returns:
            dict with success, maze_matrix, metadata, file_size_bytes, error.
        """
        failure = {"success": False, "maze_matrix": None, "metadata": None, "file_size_bytes": 0}
        if not isinstance(load_path, str) or not load_path.strip():
            return {**failure, "error": "load_path must be a non-empty string"}
        if not os.path.isfile(load_path):
            return {**failure, "error": f"file not found: {load_path}"}
        if not load_path.lower().endswith(".npy"):
            return {**failure, "error": "unsupported file format; expected a .npy file"}

        try:
            size = os.path.getsize(load_path)
            data = np.load(load_path, allow_pickle=True)
        except Exception as exc:  # noqa: BLE001 - corrupted files must not crash the program
            return {**failure, "error": f"file is corrupt or unreadable: {exc}"}

        if (
            isinstance(data, np.ndarray)
            and data.dtype == object
            and data.ndim == 0
            and isinstance(data.item(), dict)
            and "maze_matrix" in data.item()
        ):
            payload = data.item()
            maze = payload["maze_matrix"]
            metadata = dict(payload.get("metadata", {}) or {})
            metadata["format_version"] = payload.get("format_version")
            metadata["saved_at"] = payload.get("saved_at")
        else:
            maze = data
            metadata = {"source": "raw_numpy_array"}

        errors = check_maze_format(maze)
        if errors:
            return {**failure, "file_size_bytes": int(size), "error": "; ".join(errors)}

        return {
            "success": True,
            "maze_matrix": np.asarray(maze),
            "metadata": metadata,
            "file_size_bytes": int(size),
            "error": None,
        }

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze file and run full validation on it.

        Returns the load_maze result extended with `validation` and `valid` keys.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {**loaded, "valid": False, "validation": None}
        validation = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        return {**loaded, "valid": validation["valid"], "validation": validation}
