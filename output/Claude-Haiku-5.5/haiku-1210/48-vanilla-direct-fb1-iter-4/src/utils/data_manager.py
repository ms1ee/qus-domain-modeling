"""Maze data persistence in numpy (.npy) format."""

import os
import time
from pathlib import Path

import numpy as np

from algorithms._common import ensure_maze_array
from maze_validator import MazeValidator

NPY_SUFFIX = ".npy"
FORMAT_VERSION = 1


def _failure(message, path=None):
    return {"success": False, "error": message, "path": path}


class DataManager:
    """Saves and loads maze matrices together with metadata as .npy files."""

    def __init__(self):
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        The file holds a 0-d object array with a dict {"maze_matrix", "metadata"}.

        Args:
            maze_matrix: uint8 0/1 matrix.
            save_path: destination path; ".npy" is appended when no suffix is given.
            metadata: optional dict of metadata (e.g. start_point, end_point).

        Returns:
            dict with success, error, path and file_size_bytes.
        """
        try:
            arr = ensure_maze_array(maze_matrix)
        except ValueError as exc:
            return _failure(str(exc))
        if save_path is None:
            return _failure("save_path must not be None")
        try:
            path = Path(os.fspath(save_path))
        except TypeError:
            return _failure("save_path must be a string or path-like object")
        if path.suffix == "":
            path = path.with_name(path.name + NPY_SUFFIX)
        if path.suffix.lower() != NPY_SUFFIX:
            return _failure(f"save_path must end with {NPY_SUFFIX}, got '{path.suffix}'", str(path))
        if metadata is not None and not isinstance(metadata, dict):
            return _failure("metadata must be a dictionary or None", str(path))

        meta = dict(metadata or {})
        meta.update({
            "shape": list(arr.shape),
            "dtype": "uint8",
            "format_version": FORMAT_VERSION,
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        payload = np.empty((), dtype=object)
        payload[()] = {"maze_matrix": arr.astype(np.uint8), "metadata": meta}

        try:
            if path.parent and not path.parent.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
            np.save(str(path), payload, allow_pickle=True)
            size = os.path.getsize(path)
        except OSError as exc:
            return _failure(f"failed to save maze: {exc}", str(path))

        return {"success": True, "error": None, "path": str(path), "file_size_bytes": int(size)}

    def load_maze(self, load_path):
        """Load a maze saved by save_maze or a plain numpy array file.

        Returns:
            dict with success, error, maze_matrix (uint8 ndarray or None),
            metadata (dict), validation (MazeValidator report or None) and path.
        """
        if load_path is None:
            return _failure("load_path must not be None")
        try:
            path = Path(os.fspath(load_path))
        except TypeError:
            return _failure("load_path must be a string or path-like object")
        if not path.exists():
            return _failure(f"file not found: {path}", str(path))
        if path.suffix.lower() != NPY_SUFFIX:
            return _failure(f"unsupported file format '{path.suffix}'; expected {NPY_SUFFIX}", str(path))
        try:
            raw = np.load(str(path), allow_pickle=True)
        except Exception as exc:
            return _failure(f"invalid or corrupted numpy file: {exc}", str(path))

        metadata = {}
        if isinstance(raw, np.ndarray) and raw.dtype == object and raw.ndim == 0:
            payload = raw.item()
            if not (isinstance(payload, dict) and "maze_matrix" in payload):
                return _failure("object array does not contain a maze payload", str(path))
            maze = payload["maze_matrix"]
            metadata = dict(payload.get("metadata") or {})
        else:
            maze = raw

        try:
            arr = ensure_maze_array(maze)
        except ValueError as exc:
            return _failure(f"invalid maze data: {exc}", str(path))

        arr = arr.astype(np.uint8)
        metadata.setdefault("shape", list(arr.shape))
        metadata.setdefault("dtype", "uint8")
        validation = self._validator.validate(arr)
        return {
            "success": True,
            "error": None,
            "maze_matrix": arr,
            "metadata": metadata,
            "validation": validation,
            "path": str(path),
        }
