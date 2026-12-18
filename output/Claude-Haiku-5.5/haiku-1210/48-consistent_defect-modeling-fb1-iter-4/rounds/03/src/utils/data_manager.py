"""Maze persistence: JSON and NumPy (.npy) save/load with validation.

Example data file referenced by the PRD: evaluation/inputs/disconnected_maze.npy
(load it with DataManager().load_maze(path) and validate with start/end points).
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator

JSON_EXT = ".json"
NPY_EXT = ".npy"


class DataManager:
    """Saves and loads maze matrices. Metadata (start/end points) is not persisted."""

    def __init__(self, validator: Optional[MazeValidator] = None) -> None:
        self.validator = validator if validator is not None else MazeValidator()
        self.save_path: Optional[str] = None
        self.load_path: Optional[str] = None

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {"success": False, "error": message, "path": None, "file_size": 0}

    def save_maze(self, maze_matrix: Any, save_path: str) -> Dict[str, Any]:
        """Save a maze matrix as JSON (.json)."""
        try:
            if not isinstance(save_path, str) or not save_path:
                return self._error("save_path must be a non-empty string")
            if os.path.splitext(save_path)[1].lower() != JSON_EXT:
                return self._error(f"save_maze requires a {JSON_EXT} file path")
            check = self.validator.validate(maze_matrix)
            if not check["valid"]:
                return self._error("cannot save invalid maze: " + "; ".join(check["error_messages"]))
            arr = np.asarray(maze_matrix)
            payload = {
                "format": "maze-matrix",
                "version": 1,
                "dtype": str(arr.dtype),
                "shape": list(arr.shape),
                "maze_matrix": arr.astype(int).tolist(),
            }
            parent = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(parent, exist_ok=True)
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            self.save_path = save_path
            return {
                "success": True,
                "error": None,
                "saved": True,
                "path": save_path,
                "file_size": int(os.path.getsize(save_path)),
            }
        except (OSError, TypeError, ValueError) as exc:
            return self._error(f"failed to save maze: {exc}")

    def save_npy(self, maze_matrix: Any, save_path: str) -> Dict[str, Any]:
        """Save a maze matrix as NumPy binary (.npy)."""
        try:
            if not isinstance(save_path, str) or not save_path:
                return self._error("save_path must be a non-empty string")
            if os.path.splitext(save_path)[1].lower() != NPY_EXT:
                return self._error(f"save_npy requires a {NPY_EXT} file path")
            check = self.validator.validate(maze_matrix)
            if not check["valid"]:
                return self._error("cannot save invalid maze: " + "; ".join(check["error_messages"]))
            parent = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(parent, exist_ok=True)
            np.save(save_path, np.asarray(maze_matrix), allow_pickle=False)
            self.save_path = save_path
            return {
                "success": True,
                "error": None,
                "saved": True,
                "path": save_path,
                "file_size": int(os.path.getsize(save_path)),
            }
        except (OSError, TypeError, ValueError) as exc:
            return self._error(f"failed to save maze: {exc}")

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load and validate a maze from .npy (or .json) file.

        Returns {"success", "maze_matrix", "error", "file_size"}. Metadata is not loaded.
        """
        try:
            if not isinstance(load_path, str) or not load_path:
                return self._error("load_path must be a non-empty string")
            if not os.path.isfile(load_path):
                return self._error(f"file not found: {load_path}")
            ext = os.path.splitext(load_path)[1].lower()
            file_size = int(os.path.getsize(load_path))
            if ext == NPY_EXT:
                try:
                    arr = np.load(load_path, allow_pickle=False)
                except (OSError, ValueError, EOFError) as exc:
                    return self._error(f"invalid or corrupted .npy file: {exc}")
            elif ext == JSON_EXT:
                arr = self._load_json_array(load_path)
                if isinstance(arr, str):
                    return self._error(arr)
            else:
                return self._error(f"unsupported file format '{ext}': use {NPY_EXT} or {JSON_EXT}")

            if not isinstance(arr, np.ndarray):
                return self._error("loaded data is not a numpy.ndarray")
            check = self.validator.validate(arr)
            if not check["valid"]:
                return self._error("loaded maze is invalid: " + "; ".join(check["error_messages"]))

            self.load_path = load_path
            return {
                "success": True,
                "error": None,
                "maze_matrix": arr,
                "file_size": file_size,
            }
        except Exception as exc:  # noqa: BLE001 - keep API non-crashing
            return self._error(f"failed to load maze: {exc}")

    @staticmethod
    def _load_json_array(path: str) -> Any:
        """Parse a JSON maze file; returns ndarray or an error string."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError) as exc:
            return f"invalid or corrupted .json file: {exc}"
        if not isinstance(payload, dict) or "maze_matrix" not in payload:
            return "invalid .json maze file: missing 'maze_matrix'"
        try:
            arr = np.array(payload["maze_matrix"], dtype=np.uint8)
        except (TypeError, ValueError) as exc:
            return f"invalid maze data in .json file: {exc}"
        shape = payload.get("shape")
        if shape is not None and list(arr.shape) != list(shape):
            return "integrity check failed: stored shape does not match matrix data"
        return arr
