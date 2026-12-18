"""Saving and loading mazes in numpy (.npy) format with metadata."""

import os
from datetime import datetime, timezone

import numpy as np

from algorithms.common import prepare_maze
from maze_validator import MazeValidator

FORMAT_VERSION = 1


def _failure(message):
    return {"success": False, "error": message}


class DataManager:
    """Persists maze matrices and metadata as .npy files."""

    def __init__(self):
        self.save_path = None
        self.load_path = None

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze and its metadata to a .npy file.

        The file stores a 0-d object array holding a dict with the maze matrix,
        metadata, and a format version.

        Returns:
            dict with success, error, path, file_size_bytes, metadata.
        """
        try:
            path = os.fspath(save_path)
        except TypeError:
            return _failure("save_path must be a string or path-like object")
        if not path.lower().endswith(".npy"):
            return _failure("save_path must end with the .npy extension")
        if metadata is not None and not isinstance(metadata, dict):
            return _failure("metadata must be a dictionary or None")
        try:
            maze = prepare_maze(maze_matrix)
        except ValueError as exc:
            return _failure(f"invalid maze matrix: {exc}")

        meta = dict(metadata or {})
        meta.setdefault("algorithm", None)
        meta.setdefault("size", int(max(maze.shape)))
        meta.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        meta.setdefault("extra", {})
        meta["shape"] = list(maze.shape)
        meta["dtype"] = "uint8"

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = np.empty((), dtype=object)
            payload[()] = {
                "format_version": FORMAT_VERSION,
                "maze_matrix": maze,
                "metadata": meta,
            }
            np.save(path, payload, allow_pickle=True)
            size_bytes = os.path.getsize(path)
        except OSError as exc:
            return _failure(f"could not save maze to {path!r}: {exc}")

        self.save_path = path
        return {
            "success": True,
            "error": None,
            "path": path,
            "file_size_bytes": int(size_bytes),
            "file_size": f"{size_bytes / 1024:.2f} KB",
            "metadata": meta,
        }

    def load_maze(self, load_path):
        """Load a maze from a .npy file, validating format and integrity.

        Plain numpy arrays (e.g. raw maze files) and files written by save_maze
        are both accepted. Connectivity problems are reported in the
        'validation' entry rather than failing the load.

        Returns:
            dict with success, error, maze_matrix, metadata, validation.
        """
        try:
            path = os.fspath(load_path)
        except TypeError:
            return _failure("load_path must be a string or path-like object")
        if not path.lower().endswith(".npy"):
            return _failure("load_path must point to a .npy file")
        if not os.path.isfile(path):
            return _failure(f"file not found: {path!r}")
        try:
            data = np.load(path, allow_pickle=True)
        except Exception as exc:  # noqa: BLE001 - any read failure is a format error
            return _failure(f"file is not a valid .npy file or is corrupted: {exc}")

        metadata = {}
        if isinstance(data, np.ndarray) and data.dtype == object and data.ndim == 0:
            payload = data.item()
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                return _failure("unrecognized .npy payload: missing 'maze_matrix'")
            maze_raw = payload["maze_matrix"]
            stored = payload.get("metadata") or {}
            metadata = dict(stored) if isinstance(stored, dict) else {}
        else:
            maze_raw = data

        try:
            maze = prepare_maze(maze_raw)
        except ValueError as exc:
            return _failure(f"invalid maze data: {exc}")

        metadata["shape"] = list(maze.shape)
        metadata["dtype"] = str(maze.dtype)
        metadata.setdefault("size", int(max(maze.shape)))
        validation = MazeValidator().validate(maze)

        self.load_path = path
        return {
            "success": True,
            "error": None,
            "maze_matrix": maze,
            "metadata": metadata,
            "validation": validation,
        }
