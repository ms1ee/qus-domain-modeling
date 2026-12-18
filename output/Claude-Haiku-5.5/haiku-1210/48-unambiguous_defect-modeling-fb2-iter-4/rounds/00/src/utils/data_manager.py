"""Saving and loading maze data (.npy matrices with .json metadata)."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

import numpy as np

from common import validate_maze_matrix


def _jsonable(value: Any) -> Any:
    """Recursively convert values into JSON-serialisable Python objects."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def _ensure_npy(path: str) -> str:
    """Append the .npy suffix when missing."""
    return path if path.lower().endswith(".npy") else path + ".npy"


class DataManager:
    """Saves and loads maze matrices in .npy format with JSON metadata."""

    FORMAT_TAG = "maze-npy-v1"

    def __init__(self, save_path: Optional[str] = None, load_path: Optional[str] = None):
        self.save_path = save_path
        self.load_path = load_path

    @staticmethod
    def metadata_path_for(npy_path: str) -> str:
        """Return the JSON metadata path associated with a .npy file."""
        return os.path.splitext(npy_path)[0] + ".json"

    def save(self, maze_matrix, save_path: Optional[str] = None,
             metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix and optional metadata.

        Returns:
            dict with keys: success, path, metadata_path, error.
        """
        path = save_path or self.save_path
        if not path:
            return self._save_failure("no save path provided")
        try:
            maze = validate_maze_matrix(maze_matrix)
        except ValueError as exc:
            return self._save_failure(str(exc))
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dict or None")

        path = _ensure_npy(str(path))
        meta_path = self.metadata_path_for(path)
        meta = dict(metadata or {})
        meta.update({
            "format": self.FORMAT_TAG,
            "rows": int(maze.shape[0]),
            "cols": int(maze.shape[1]),
        })
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(_jsonable(meta), handle, indent=2)
        except OSError as exc:
            return self._save_failure(f"could not write files: {exc}")

        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze matrix and its metadata (if present).

        Returns:
            dict with keys: success, maze_matrix, metadata, path, error.
        """
        path = load_path or self.load_path
        if not path:
            return self._load_failure("no load path provided")
        path = str(path)
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return self._load_failure(f"could not read {path}: {exc}")
        if not isinstance(data, np.ndarray):
            return self._load_failure(f"{path} does not contain a single array")
        try:
            maze = validate_maze_matrix(data)
        except ValueError as exc:
            return self._load_failure(f"invalid maze data in {path}: {exc}")

        metadata: Dict[str, Any] = {}
        meta_path = self.metadata_path_for(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded_meta = json.load(handle)
                if isinstance(loaded_meta, dict):
                    metadata = loaded_meta
            except (OSError, json.JSONDecodeError):
                metadata = {}

        return {
            "success": True,
            "maze_matrix": maze,
            "metadata": metadata,
            "path": path,
            "error": None,
        }

    @staticmethod
    def _save_failure(message: str) -> Dict[str, Any]:
        return {"success": False, "path": None, "metadata_path": None, "error": message}

    @staticmethod
    def _load_failure(message: str) -> Dict[str, Any]:
        return {"success": False, "maze_matrix": None, "metadata": {}, "path": None,
                "error": message}
