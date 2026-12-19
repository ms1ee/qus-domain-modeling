"""Saving and loading maze data (JSON export, NumPy .npy import)."""
from __future__ import annotations

import json
import os
from typing import Any, Dict

import numpy as np


def _human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{num_bytes} B"


class DataManager:
    """Read and write maze matrices. Metadata is not stored."""

    JSON_EXTENSION = ".json"
    NPY_EXTENSION = ".npy"
    FORMAT_TAG = "maze-json"

    def __init__(self, base_directory: str = ".") -> None:
        self.base_directory = base_directory

    def _resolve(self, path: str) -> str:
        if os.path.isabs(path):
            return path
        return os.path.join(self.base_directory, path)

    def save_maze(self, maze_matrix: Any, save_path: Any) -> Dict[str, Any]:
        """Save a maze matrix as JSON.

        Returns ``saved``, ``path``, ``file_size_bytes``, ``file_size`` and ``error``.
        """
        result: Dict[str, Any] = {
            "saved": False,
            "path": None,
            "file_size_bytes": 0,
            "file_size": "0 B",
            "error": None,
        }
        try:
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("Save path must be a non-empty string.")
            if maze_matrix is None:
                raise ValueError("Maze matrix is None.")
            grid = np.asarray(maze_matrix)
            if grid.size == 0:
                raise ValueError("Maze matrix is empty.")
            if grid.ndim != 2:
                raise ValueError(f"Maze matrix must be 2-dimensional, got {grid.ndim} dimension(s).")
            if grid.dtype.kind not in "biu":
                raise ValueError(f"Maze matrix must be integer-valued, got dtype {grid.dtype}.")
            path = self._resolve(save_path)
            if not path.lower().endswith(self.JSON_EXTENSION):
                raise ValueError("Maze files must be saved with the .json extension.")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {"format": self.FORMAT_TAG, "version": 1, "maze_matrix": grid.tolist()}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size_bytes = os.path.getsize(path)
            result.update(
                saved=True,
                path=path,
                file_size_bytes=size_bytes,
                file_size=_human_size(size_bytes),
            )
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze matrix from a ``.npy`` file.

        Returns ``loaded``, ``maze_matrix``, ``load_status`` and ``error``.
        Metadata is not loaded.
        """
        result: Dict[str, Any] = {
            "loaded": False,
            "maze_matrix": None,
            "load_status": "failed",
            "error": None,
        }
        if not isinstance(load_path, str) or not load_path.strip():
            result["error"] = "Load path must be a non-empty string."
            return result
        path = self._resolve(load_path)
        if not path.lower().endswith(self.NPY_EXTENSION):
            result["error"] = "Maze files must be loaded from the .npy format."
            return result
        if not os.path.isfile(path):
            result["error"] = f"File not found: {path}"
            return result
        if os.path.getsize(path) == 0:
            result["error"] = f"File is empty: {path}"
            return result
        try:
            array = np.load(path, allow_pickle=False)
        except Exception as exc:
            result["error"] = f"File is not a valid .npy file or is corrupted: {exc}"
            return result
        if not isinstance(array, np.ndarray):
            result["error"] = "Loaded .npy content is not an array."
            return result
        if array.size == 0:
            result["error"] = "Loaded maze matrix is empty."
            return result
        if array.dtype.kind not in "biuf":
            result["error"] = f"Loaded maze matrix is not numeric (dtype {array.dtype})."
            return result
        result.update(loaded=True, maze_matrix=array, load_status="success")
        return result

    def load_json(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze matrix written by :meth:`save_maze`."""
        result: Dict[str, Any] = {
            "loaded": False,
            "maze_matrix": None,
            "load_status": "failed",
            "error": None,
        }
        if not isinstance(load_path, str) or not load_path.strip():
            result["error"] = "Load path must be a non-empty string."
            return result
        path = self._resolve(load_path)
        if not path.lower().endswith(self.JSON_EXTENSION):
            result["error"] = "JSON maze files must have the .json extension."
            return result
        if not os.path.isfile(path):
            result["error"] = f"File not found: {path}"
            return result
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict) or payload.get("format") != self.FORMAT_TAG:
                raise ValueError("Unrecognized maze JSON format.")
            array = np.asarray(payload["maze_matrix"])
            if array.size == 0 or array.ndim != 2 or array.dtype.kind not in "biu":
                raise ValueError("Stored maze matrix is invalid.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result["error"] = f"Failed to load JSON maze: {exc}"
            return result
        result.update(loaded=True, maze_matrix=array, load_status="success")
        return result
