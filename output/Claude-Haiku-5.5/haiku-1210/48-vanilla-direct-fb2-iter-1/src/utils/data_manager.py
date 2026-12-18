"""Save and load mazes in NumPy .npy format with optional metadata."""
import os
from datetime import datetime
from pathlib import Path

import numpy as np

from config import MAZE_FILE_EXTENSION
from maze_validator import MazeValidator


class DataManager:
    """Persist maze matrices and metadata to .npy files and read them back."""

    def __init__(self):
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and metadata to a .npy file.

        Args:
            maze_matrix: numpy.ndarray maze (values 0/1).
            save_path: destination path; ".npy" is appended if no suffix is given.
            metadata: optional dict stored alongside the maze.

        Returns:
            dict with success, path, file_size_bytes, shape, dtype and error.
        """
        failure = {"success": False, "path": None, "file_size_bytes": 0,
                   "shape": None, "dtype": None}
        errors = self._validator.check_format(maze_matrix)
        if errors:
            return {**failure, "error": "cannot save invalid maze: " + "; ".join(errors)}
        if save_path is None or str(save_path).strip() == "":
            return {**failure, "error": "save path must be a non-empty string"}
        if metadata is not None and not isinstance(metadata, dict):
            return {**failure, "error": "metadata must be a dictionary or None"}

        try:
            path = Path(str(save_path))
            if path.suffix == "":
                path = path.with_name(path.name + MAZE_FILE_EXTENSION)
            elif path.suffix.lower() != MAZE_FILE_EXTENSION:
                return {**failure, "error": f"unsupported file extension '{path.suffix}'; use .npy"}
            if path.parent and not path.parent.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return {**failure, "error": f"cannot create directory for save path: {exc}"}

        payload = np.empty((), dtype=object)
        payload[()] = {
            "format_version": 1,
            "maze_matrix": np.array(maze_matrix, copy=True),
            "metadata": dict(metadata) if metadata else {},
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        }
        try:
            np.save(str(path), payload, allow_pickle=True)
            size = os.path.getsize(str(path))
        except OSError as exc:
            return {**failure, "error": f"failed to write file: {exc}"}

        return {
            "success": True,
            "path": str(path),
            "file_size_bytes": int(size),
            "file_size_kb": round(size / 1024.0, 3),
            "shape": tuple(int(x) for x in maze_matrix.shape),
            "dtype": str(maze_matrix.dtype),
            "error": None,
        }

    def load_maze(self, load_path):
        """Load a maze and its metadata from a .npy file.

        Plain numeric .npy arrays are accepted as mazes with empty metadata.

        Returns:
            dict with success, maze_matrix, metadata, path, shape, error.
        """
        failure = {"success": False, "maze_matrix": None, "metadata": {},
                   "path": None, "shape": None}
        if load_path is None or str(load_path).strip() == "":
            return {**failure, "error": "load path must be a non-empty string"}
        path = Path(str(load_path))
        if not path.exists():
            return {**failure, "error": f"file not found: {path}"}
        if not path.is_file():
            return {**failure, "error": f"path is not a file: {path}"}
        if path.suffix.lower() != MAZE_FILE_EXTENSION:
            return {**failure, "error": f"unsupported file format '{path.suffix}'; expected .npy"}

        try:
            data = np.load(str(path), allow_pickle=True)
        except Exception as exc:
            return {**failure, "error": f"invalid or corrupted numpy file: {exc}"}

        if not isinstance(data, np.ndarray):
            try:
                data.close()
            except Exception:
                pass
            return {**failure, "error": "archive files (.npz) are not supported"}

        metadata = {}
        if data.dtype == object:
            if data.ndim != 0:
                return {**failure, "error": "object array payload has unexpected shape"}
            payload = data.item()
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                return {**failure, "error": "unrecognized payload in .npy file"}
            maze = payload["maze_matrix"]
            raw_meta = payload.get("metadata") or {}
            metadata = dict(raw_meta) if isinstance(raw_meta, dict) else {}
        else:
            maze = data

        if not isinstance(maze, np.ndarray):
            return {**failure, "error": "stored maze is not a numpy.ndarray"}
        errors = self._validator.check_format(maze)
        if errors:
            return {**failure, "error": "invalid maze data: " + "; ".join(errors)}

        return {
            "success": True,
            "maze_matrix": maze,
            "metadata": metadata,
            "path": str(path),
            "shape": tuple(int(x) for x in maze.shape),
            "error": None,
        }
