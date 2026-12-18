"""Saving, loading and validating mazes in numpy (.npy) format.

Files are stored as a 0-d object array holding a dict with the maze matrix and
JSON-compatible metadata. Plain .npy files containing a 0/1 matrix (for example
evaluation/inputs/disconnected_maze.npy) are also accepted when loading.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional, Union

import numpy as np

from config import NPY_EXTENSION
from maze_validator import MazeValidator

PathLike = Union[str, "os.PathLike[str]"]


class DataManager:
    """Maze persistence helper."""

    FORMAT_TAG = "maze-npy"
    FORMAT_VERSION = 1

    def __init__(self, validator: Optional[MazeValidator] = None) -> None:
        self._validator = validator or MazeValidator()

    def save_maze(self, maze_matrix: Any, save_path: PathLike, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix with optional metadata to a .npy file.

        Returns a dict: success (bool), save_status (str), path (str or None),
        file_size_bytes (int), file_size_kb (float), error (str or None).
        """
        result: Dict[str, Any] = {
            "success": False,
            "save_status": "failed",
            "path": None,
            "file_size_bytes": 0,
            "file_size_kb": 0.0,
            "error": None,
        }
        errors = self._validator.check_matrix_format(maze_matrix)
        if errors:
            result["error"] = "invalid maze matrix: " + "; ".join(errors)
            return result

        try:
            path = self._resolve_npy_path(save_path)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            result["error"] = f"metadata must be a dict or None, got {type(metadata).__name__}"
            return result
        try:
            safe_metadata = json.loads(json.dumps(metadata, default=str))
        except (TypeError, ValueError) as exc:
            result["error"] = f"metadata could not be serialised: {exc}"
            return result

        payload = {
            "format": self.FORMAT_TAG,
            "version": self.FORMAT_VERSION,
            "maze_matrix": np.array(maze_matrix, dtype=np.uint8, copy=True),
            "metadata": safe_metadata,
        }
        wrapper = np.empty((), dtype=object)
        wrapper[()] = payload
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "wb") as handle:
                np.save(handle, wrapper, allow_pickle=True)
            size = path.stat().st_size
        except OSError as exc:
            result["error"] = f"failed to write file: {exc}"
            return result

        result.update(
            {
                "success": True,
                "save_status": "saved",
                "path": str(path),
                "file_size_bytes": size,
                "file_size_kb": round(size / 1024.0, 3),
            }
        )
        return result

    def load_maze(self, load_path: PathLike) -> Dict[str, Any]:
        """Load a maze from a .npy file and validate its matrix format.

        Returns a dict: success (bool), load_status (str), maze_matrix (ndarray or None),
        metadata (dict), error (str or None).
        """
        result: Dict[str, Any] = {
            "success": False,
            "load_status": "failed",
            "maze_matrix": None,
            "metadata": {},
            "error": None,
        }
        try:
            path = Path(load_path)
        except TypeError:
            result["error"] = f"load_path must be a path string, got {type(load_path).__name__}"
            return result
        if not path.exists():
            result["error"] = f"file not found: {path}"
            return result
        if path.suffix.lower() != NPY_EXTENSION:
            result["error"] = f"unsupported file extension '{path.suffix}', expected {NPY_EXTENSION}"
            return result

        try:
            raw = np.load(path, allow_pickle=True)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"file is not a readable .npy file: {exc}"
            return result

        if raw.dtype == object:
            payload = raw.item() if raw.shape == () else None
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                result["error"] = "object array does not contain a recognised maze payload"
                return result
            maze = payload["maze_matrix"]
            metadata = dict(payload.get("metadata") or {})
        else:
            maze = raw
            metadata = {}

        maze = self._coerce_binary_dtype(maze, metadata)
        errors = self._validator.check_matrix_format(maze)
        if errors:
            result["error"] = "loaded data is not a valid maze: " + "; ".join(errors)
            return result

        metadata["shape"] = list(maze.shape)
        metadata["source_file"] = str(path)
        result.update(
            {
                "success": True,
                "load_status": "loaded",
                "maze_matrix": maze,
                "metadata": metadata,
            }
        )
        return result

    @staticmethod
    def _coerce_binary_dtype(maze: Any, metadata: Dict[str, Any]) -> Any:
        """Convert numeric 0/1 matrices with a wider dtype to uint8."""
        if (
            isinstance(maze, np.ndarray)
            and maze.dtype.kind in "biuf"
            and maze.dtype != np.uint8
            and maze.size
            and np.isin(maze, (0, 1)).all()
        ):
            metadata["original_dtype"] = str(maze.dtype)
            return maze.astype(np.uint8)
        return maze

    @staticmethod
    def _resolve_npy_path(save_path: PathLike) -> Path:
        if not isinstance(save_path, (str, os.PathLike)):
            raise TypeError(f"save_path must be a path string, got {type(save_path).__name__}")
        path = Path(save_path)
        if path.suffix == "":
            path = path.with_suffix(NPY_EXTENSION)
        if path.suffix.lower() != NPY_EXTENSION:
            raise ValueError(f"save_path must end with {NPY_EXTENSION}, got '{path.suffix}'")
        return path
