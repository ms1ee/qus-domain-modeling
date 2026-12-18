"""Saving and loading of maze data (JSON and NumPy formats)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import is_integer_like
from config import PROJECT_ROOT

NPY_MAGIC = b"\x93NUMPY"


def _failure(message: str, file_path: Optional[str] = None) -> Dict[str, Any]:
    return {
        "success": False,
        "error": message,
        "file_path": file_path,
        "file_format": None,
        "file_size": 0,
        "save_status": "failed",
        "load_status": "failed",
        "maze_matrix": None,
    }


class DataManager:
    """Reads and writes maze matrices.

    Relative paths are resolved against ``base_directory`` first; for loading,
    the current working directory and the project root are also searched.
    Metadata (generation time, algorithm, etc.) is intentionally not stored.
    """

    def __init__(self, base_directory: Optional[str] = None) -> None:
        self.base_directory = os.path.abspath(base_directory or PROJECT_ROOT)

    def resolve_path(self, path: str, for_loading: bool = False) -> str:
        """Return an absolute path for ``path``."""
        if os.path.isabs(path):
            return path
        candidates = [
            os.path.join(self.base_directory, path),
            os.path.join(os.getcwd(), path),
            os.path.join(PROJECT_ROOT, path),
        ]
        if for_loading:
            for candidate in candidates:
                if os.path.exists(candidate):
                    return candidate
        return candidates[0]

    @staticmethod
    def _check_matrix(maze_matrix) -> Optional[str]:
        if not isinstance(maze_matrix, np.ndarray):
            return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        if maze_matrix.size == 0:
            return "maze_matrix is empty"
        if maze_matrix.ndim != 2:
            return f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
        if not is_integer_like(maze_matrix.dtype):
            return f"maze_matrix has non-numeric data type {maze_matrix.dtype}"
        return None

    def save_maze(self, maze_matrix, save_path: str) -> Dict[str, Any]:
        """Save a maze matrix as a JSON file (.json)."""
        error = self._check_matrix(maze_matrix)
        if error:
            return _failure(error)
        if not isinstance(save_path, str) or not save_path.lower().endswith(".json"):
            return _failure("save_path must be a string ending with .json")
        full_path = self.resolve_path(save_path)
        payload = {
            "format": "maze-json",
            "version": 1,
            "dtype": str(maze_matrix.dtype),
            "shape": [int(maze_matrix.shape[0]), int(maze_matrix.shape[1])],
            "maze_matrix": maze_matrix.tolist(),
        }
        try:
            directory = os.path.dirname(full_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            file_size = os.path.getsize(full_path)
        except OSError as exc:
            return _failure(f"could not write file {full_path}: {exc}", full_path)
        return {
            "success": True,
            "error": None,
            "file_path": full_path,
            "file_format": "json",
            "file_size": file_size,
            "save_status": "saved",
            "load_status": None,
            "maze_matrix": None,
        }

    def save_maze_npy(self, maze_matrix, save_path: str) -> Dict[str, Any]:
        """Save a maze matrix in NumPy binary format (.npy)."""
        error = self._check_matrix(maze_matrix)
        if error:
            return _failure(error)
        if not isinstance(save_path, str) or not save_path.lower().endswith(".npy"):
            return _failure("save_path must be a string ending with .npy")
        full_path = self.resolve_path(save_path)
        try:
            directory = os.path.dirname(full_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            np.save(full_path, maze_matrix, allow_pickle=False)
            file_size = os.path.getsize(full_path)
        except OSError as exc:
            return _failure(f"could not write file {full_path}: {exc}", full_path)
        return {
            "success": True,
            "error": None,
            "file_path": full_path,
            "file_format": "npy",
            "file_size": file_size,
            "save_status": "saved",
            "load_status": None,
            "maze_matrix": None,
        }

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a maze matrix from a .npy file, validating format and integrity."""
        if not isinstance(load_path, str) or not load_path.lower().endswith(".npy"):
            return _failure("load_path must be a string ending with .npy")
        full_path = self.resolve_path(load_path, for_loading=True)
        if not os.path.isfile(full_path):
            return _failure(f"file not found: {full_path}", full_path)
        try:
            with open(full_path, "rb") as handle:
                header = handle.read(len(NPY_MAGIC))
            if header != NPY_MAGIC:
                return _failure("file is not a valid .npy file (bad header)", full_path)
            matrix = np.load(full_path, allow_pickle=False)
            file_size = os.path.getsize(full_path)
        except (OSError, ValueError, EOFError) as exc:
            return _failure(f"corrupted or unreadable .npy file: {exc}", full_path)
        error = self._check_matrix(matrix)
        if error:
            return _failure(f"integrity check failed: {error}", full_path)
        return {
            "success": True,
            "error": None,
            "file_path": full_path,
            "file_format": "npy",
            "file_size": file_size,
            "save_status": None,
            "load_status": "success",
            "maze_matrix": matrix,
        }

    def load_maze_json(self, load_path: str) -> Dict[str, Any]:
        """Load a maze matrix previously saved with :meth:`save_maze`."""
        if not isinstance(load_path, str) or not load_path.lower().endswith(".json"):
            return _failure("load_path must be a string ending with .json")
        full_path = self.resolve_path(load_path, for_loading=True)
        if not os.path.isfile(full_path):
            return _failure(f"file not found: {full_path}", full_path)
        try:
            with open(full_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            matrix = np.array(payload["maze_matrix"], dtype=payload.get("dtype", "uint8"))
            file_size = os.path.getsize(full_path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return _failure(f"corrupted or invalid JSON maze file: {exc}", full_path)
        error = self._check_matrix(matrix)
        if error:
            return _failure(f"integrity check failed: {error}", full_path)
        return {
            "success": True,
            "error": None,
            "file_path": full_path,
            "file_format": "json",
            "file_size": file_size,
            "save_status": None,
            "load_status": "success",
            "maze_matrix": matrix,
        }
