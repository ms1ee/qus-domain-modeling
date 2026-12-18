"""Saving and loading mazes in numpy (.npy) format with JSON metadata.

The maze matrix is stored in the .npy file. Metadata is stored in a sidecar
file named '<name>.meta.json' next to it, so the .npy payload stays a plain
numeric array that can be loaded without pickle.
"""

import json
import os
from datetime import datetime

import numpy as np

META_SUFFIX = ".meta.json"


class DataManager:
    """Saves and loads maze matrices with their metadata."""

    def __init__(self):
        self.save_path = None
        self.file_size = 0

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to save_path (.npy is appended if missing).

        Returns a dict with saved, error, save_path, metadata_path, file_size.
        """
        if not isinstance(maze_matrix, np.ndarray):
            return self._save_failure("maze_matrix must be a numpy.ndarray")
        if maze_matrix.size == 0 or maze_matrix.ndim != 2:
            return self._save_failure("maze_matrix must be a non-empty two-dimensional array")
        if not isinstance(save_path, str) or not save_path.strip():
            return self._save_failure("save_path must be a non-empty string")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dictionary or None")

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze_matrix)
        except (OSError, ValueError) as exc:
            return self._save_failure(f"failed to save maze: {exc}")

        meta = {
            "algorithm_name": "unknown",
            "generation_time": None,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "description": "",
        }
        meta.update(metadata or {})
        meta_path = os.path.splitext(path)[0] + META_SUFFIX
        try:
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return self._save_failure(f"failed to save metadata: {exc}")

        self.save_path = path
        self.file_size = os.path.getsize(path)
        return {
            "saved": True,
            "error": None,
            "save_path": path,
            "metadata_path": meta_path,
            "file_size": self.file_size,
        }

    @staticmethod
    def _save_failure(error):
        return {
            "saved": False,
            "error": error,
            "save_path": None,
            "metadata_path": None,
            "file_size": 0,
        }

    @staticmethod
    def _load_failure(error):
        return {
            "loaded": False,
            "error": error,
            "maze_matrix": None,
            "metadata": {},
            "file_size": 0,
        }

    def load_maze(self, load_path):
        """Load a maze from a .npy file and parse its metadata.

        Returns a dict with loaded, error, maze_matrix, metadata, file_size.
        Maze content is not validated for connectivity here; use MazeValidator.
        """
        if not isinstance(load_path, str) or not load_path.strip():
            return self._load_failure("load_path must be a non-empty string")
        if not os.path.isfile(load_path):
            return self._load_failure(f"file not found: {load_path}")
        if os.path.splitext(load_path)[1].lower() != ".npy":
            return self._load_failure("unsupported file format; expected a .npy file")

        try:
            data = np.load(load_path, allow_pickle=False)
        except Exception as exc:  # corrupted or invalid numpy files
            return self._load_failure(f"file is not a valid .npy file or is corrupted: {exc}")

        if not isinstance(data, np.ndarray):
            return self._load_failure("file does not contain a numpy array")
        if data.dtype == object:
            return self._load_failure("object arrays are not supported as maze data")
        if data.ndim != 2 or data.size == 0:
            return self._load_failure(
                f"invalid maze shape {data.shape}: expected a non-empty 2-D matrix"
            )

        metadata = self._read_metadata(load_path)
        metadata["shape"] = list(data.shape)
        metadata["dtype"] = str(data.dtype)
        return {
            "loaded": True,
            "error": None,
            "maze_matrix": data,
            "metadata": metadata,
            "file_size": os.path.getsize(load_path),
        }

    @staticmethod
    def _read_metadata(load_path):
        meta_path = os.path.splitext(load_path)[0] + META_SUFFIX
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}
