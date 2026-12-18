"""Saving and loading maze data as .npy files with JSON metadata sidecars."""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator

METADATA_SUFFIX = ".meta.json"


class DataManager:
    """Manages persistence of maze matrices and their metadata.

    Each maze <name>.npy may have a sidecar <name>.meta.json holding metadata.
    """

    def __init__(self, save_path: Optional[str] = None, load_path: Optional[str] = None, config: Any = None) -> None:
        self.save_path = save_path
        self.load_path = load_path
        self.config = config
        self.validator = MazeValidator()

    @staticmethod
    def metadata_path_for(npy_path: str) -> str:
        """Return the metadata sidecar path for a .npy file path."""
        base, _ = os.path.splitext(str(npy_path))
        return base + METADATA_SUFFIX

    def save_maze(self, maze_matrix, save_path: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix and metadata.

        Returns a dict with keys success, path, metadata_path, metadata, error.
        """
        path = save_path or self.save_path
        if not path:
            return self._failure("No save path provided")
        path = str(path)
        if not path.lower().endswith(".npy"):
            path += ".npy"
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dict or None")

        validation = self.validator.validate(maze_matrix, check_reachability=False)
        if not validation["valid"]:
            return self._failure("Invalid maze_matrix: " + "; ".join(validation["errors"]))

        maze = np.asarray(maze_matrix).astype(np.uint8)
        meta: Dict[str, Any] = {
            "rows": int(maze.shape[0]),
            "cols": int(maze.shape[1]),
            "dtype": "uint8",
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        meta.update(metadata or {})
        meta_path = self.metadata_path_for(path)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return self._failure(f"Failed to save maze: {exc}")

        return {
            "success": True,
            "path": path,
            "metadata_path": meta_path,
            "metadata": meta,
            "error": None,
        }

    def load_maze(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze from a .npy file and parse its metadata.

        Returns a dict with keys success, load_status ("success"/"failed"),
        maze_matrix, metadata, fully_connected, error.
        """
        path = load_path or self.load_path
        if not path:
            return self._load_failure("No load path provided")
        path = str(path)
        if not os.path.isfile(path):
            return self._load_failure(f"File not found: {path}")
        if not path.lower().endswith(".npy"):
            return self._load_failure(f"Unsupported file format for {path}; expected .npy")
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_failure(f"Corrupted or invalid .npy file {path}: {exc}")
        if not isinstance(data, np.ndarray):
            return self._load_failure("Loaded data is not a numpy array")

        validation = self.validator.validate(data, check_reachability=False)
        if not validation["valid"]:
            return self._load_failure("Invalid maze data: " + "; ".join(validation["errors"]))

        metadata: Dict[str, Any] = {
            "rows": int(data.shape[0]),
            "cols": int(data.shape[1]),
            "dtype": str(data.dtype),
            "open_cells": int(np.count_nonzero(data == 0)),
            "wall_cells": int(np.count_nonzero(data == 1)),
            "source_path": path,
        }
        meta_path = self.metadata_path_for(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    metadata.update(stored)
                else:
                    metadata["metadata_warning"] = "metadata file does not contain a JSON object"
            except (OSError, json.JSONDecodeError) as exc:
                metadata["metadata_warning"] = f"could not read metadata: {exc}"

        return {
            "success": True,
            "load_status": "success",
            "maze_matrix": data,
            "metadata": metadata,
            "fully_connected": self.validator.check_connectivity(data),
            "error": None,
        }

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {"success": False, "path": None, "metadata_path": None, "metadata": None, "error": message}

    @staticmethod
    def _load_failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "load_status": "failed",
            "maze_matrix": None,
            "metadata": None,
            "fully_connected": False,
            "error": message,
        }
