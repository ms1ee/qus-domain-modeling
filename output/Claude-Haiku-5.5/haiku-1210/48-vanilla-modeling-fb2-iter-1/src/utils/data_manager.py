"""Saving and loading mazes in numpy (.npy) format with metadata."""

import datetime
import json
import os

import numpy as np

from common import is_numeric_dtype
from config import Config

MAZE_FILE_FORMAT = "maze-npy-v1"


class DataManager:
    """Reads and writes maze files, preserving matrices and metadata."""

    def __init__(self, default_save_directory=None):
        self.default_save_directory = default_save_directory or Config.default_save_directory

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata to a .npy file.

        Returns a dict with keys: success, saved, error, file_path, file_size.
        """
        try:
            if not isinstance(maze_matrix, np.ndarray):
                raise TypeError("maze_matrix must be a numpy.ndarray")
            if maze_matrix.size == 0 or maze_matrix.ndim != 2:
                raise ValueError("maze_matrix must be a non-empty 2-D array")
            if not is_numeric_dtype(maze_matrix.dtype):
                raise TypeError("maze_matrix must be numeric")
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")

            path = save_path
            if not os.path.dirname(path):
                path = os.path.join(self.default_save_directory, path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            meta = dict(metadata or {})
            meta.setdefault("size", int(maze_matrix.shape[0]))
            meta.setdefault("shape", list(maze_matrix.shape))
            meta.setdefault("dtype", str(maze_matrix.dtype))
            meta.setdefault("created_at", datetime.datetime.now().isoformat())

            payload = {
                "format": MAZE_FILE_FORMAT,
                "maze": np.array(maze_matrix, copy=True),
                "metadata_json": json.dumps(meta, default=str),
            }
            np.save(path, np.array(payload, dtype=object), allow_pickle=True)
            file_size = os.path.getsize(path)
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "saved": False,
                "error": f"failed to save maze: {exc}",
                "file_path": None,
                "file_size": 0,
            }
        return {
            "success": True,
            "saved": True,
            "error": None,
            "file_path": path,
            "file_size": int(file_size),
        }

    def load_maze(self, load_path):
        """Load a maze from a .npy file.

        Returns a dict with keys: success, loaded, error, maze_matrix, metadata,
        file_path, file_size. Plain numpy arrays are accepted with empty metadata.
        """
        try:
            if not isinstance(load_path, str) or not load_path.strip():
                raise ValueError("load_path must be a non-empty string")
            if not os.path.isfile(load_path):
                raise FileNotFoundError(f"file not found: {load_path}")
            if not load_path.lower().endswith(".npy"):
                raise ValueError("unsupported file format: expected a .npy file")
            raw = np.load(load_path, allow_pickle=True)
            file_size = os.path.getsize(load_path)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_failure(f"failed to load maze: {exc}")

        metadata = {}
        if isinstance(raw, np.ndarray) and raw.dtype == object and raw.ndim == 0:
            payload = raw.item()
            if not isinstance(payload, dict) or "maze" not in payload:
                return self._load_failure("file is not a valid maze file: unrecognized payload")
            if payload.get("format") != MAZE_FILE_FORMAT:
                return self._load_failure(f"unsupported maze file format: {payload.get('format')!r}")
            maze = np.asarray(payload["maze"])
            try:
                metadata = json.loads(payload.get("metadata_json", "{}"))
            except (TypeError, ValueError):
                return self._load_failure("file metadata is corrupted")
            if not isinstance(metadata, dict):
                return self._load_failure("file metadata is corrupted")
        elif isinstance(raw, np.ndarray):
            maze = raw
        else:
            return self._load_failure("file does not contain a numpy array")

        if maze.size == 0 or maze.ndim != 2:
            return self._load_failure(f"loaded maze has invalid shape {maze.shape}")
        if not is_numeric_dtype(maze.dtype):
            return self._load_failure(f"loaded maze has non-numeric dtype {maze.dtype}")

        metadata.setdefault("size", int(maze.shape[0]))
        metadata.setdefault("shape", list(maze.shape))
        metadata.setdefault("dtype", str(maze.dtype))
        return {
            "success": True,
            "loaded": True,
            "error": None,
            "maze_matrix": maze,
            "metadata": metadata,
            "file_path": load_path,
            "file_size": int(file_size),
        }

    @staticmethod
    def _load_failure(message):
        return {
            "success": False,
            "loaded": False,
            "error": message,
            "maze_matrix": None,
            "metadata": {},
            "file_path": None,
            "file_size": 0,
        }
