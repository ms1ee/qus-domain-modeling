"""Maze persistence: JSON and NumPy (.npy) storage with validation on load."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

import numpy as np

from algorithms.common import to_maze_array


def _failure(message: str, path: str) -> Dict[str, Any]:
    return {
        "success": False,
        "error": message,
        "file_size": 0,
        "load_status": "failed",
        "save_path": path,
        "maze_matrix": None,
    }


class DataManager:
    """Saves and loads maze matrices. Metadata (start/end) is not persisted."""

    def __init__(self) -> None:
        self.save_path: str = ""
        self.load_path: str = ""
        self.file_size: int = 0

    def save(self, maze_matrix: Any, save_path: str) -> Dict[str, Any]:
        """Save a maze to a .json file. Returns save status and file size."""
        path = str(save_path)
        try:
            arr = to_maze_array(maze_matrix)
        except ValueError as exc:
            return _failure(str(exc), path)
        if os.path.splitext(path)[1].lower() != ".json":
            return _failure("save_path must have a .json extension", path)
        payload = {
            "format": "maze-json",
            "version": 1,
            "dtype": str(arr.dtype),
            "shape": [int(arr.shape[0]), int(arr.shape[1])],
            "maze_matrix": arr.astype(np.int64).tolist(),
        }
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(path)
        except OSError as exc:
            return _failure(f"cannot write file: {exc}", path)
        self.save_path = path
        self.file_size = size
        return {"success": True, "error": None, "save_path": path, "file_size": size}

    def save_npy(self, maze_matrix: Any, save_path: str) -> Dict[str, Any]:
        """Save a maze to a .npy file. Returns save status and file size."""
        path = str(save_path)
        try:
            arr = to_maze_array(maze_matrix)
        except ValueError as exc:
            return _failure(str(exc), path)
        if os.path.splitext(path)[1].lower() != ".npy":
            return _failure("save_path must have a .npy extension", path)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr, allow_pickle=False)
            size = os.path.getsize(path)
        except OSError as exc:
            return _failure(f"cannot write file: {exc}", path)
        self.save_path = path
        self.file_size = size
        return {"success": True, "error": None, "save_path": path, "file_size": size}

    def load(self, load_path: str) -> Dict[str, Any]:
        """Load a maze from .npy (or .json) with format and integrity checks.

        Metadata is not loaded; only the maze matrix is returned.
        """
        path = str(load_path)
        if not os.path.isfile(path):
            return _failure(f"file not found: {path}", path)
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".npy":
                arr = np.load(path, allow_pickle=False)
            elif extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    return _failure("JSON file does not contain a 'maze_matrix' entry", path)
                arr = np.asarray(payload["maze_matrix"])
            else:
                return _failure(f"unsupported file extension '{extension}' (use .npy or .json)", path)
        except (OSError, ValueError, EOFError, json.JSONDecodeError, KeyError) as exc:
            return _failure(f"invalid or corrupted file: {exc}", path)
        except Exception as exc:  # pragma: no cover - defensive guard
            return _failure(f"unexpected error while loading: {exc}", path)

        if not isinstance(arr, np.ndarray):
            return _failure("file does not contain a single numpy array", path)
        if arr.size == 0:
            return _failure("loaded maze matrix is empty", path)
        if arr.ndim != 2:
            return _failure(f"loaded maze must be 2-dimensional, got shape {arr.shape}", path)
        if arr.dtype.kind not in "iub":
            return _failure(f"loaded maze has non-integer dtype {arr.dtype}", path)

        self.load_path = path
        self.file_size = os.path.getsize(path)
        return {
            "success": True,
            "error": None,
            "maze_matrix": arr,
            "load_status": "loaded",
            "file_size": self.file_size,
        }
