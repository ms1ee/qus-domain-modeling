"""Saving and loading mazes in numpy (.npy) format with metadata."""

from __future__ import annotations

import datetime
import json
import os
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Manages maze persistence.

    Mazes are stored as .npy files. Metadata is stored in a sidecar JSON file
    named "<name>.meta.json" next to the .npy file, because .npy arrays cannot
    carry arbitrary metadata without pickling.
    """

    def __init__(self, base_directory: str = ".") -> None:
        self.base_directory = base_directory

    def _resolve_path(self, path: Any) -> str:
        if not isinstance(path, str) or not path.strip():
            raise ValueError("path must be a non-empty string")
        resolved = path if os.path.isabs(path) else os.path.join(self.base_directory, path)
        if not resolved.lower().endswith(".npy"):
            resolved += ".npy"
        return resolved

    @staticmethod
    def _meta_path(npy_path: str) -> str:
        return npy_path[:-len(".npy")] + ".meta.json"

    @staticmethod
    def _derive_metadata(maze: np.ndarray) -> Dict[str, Any]:
        return {
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "dtype": str(maze.dtype),
            "open_cells": int(np.count_nonzero(maze == 0)),
            "wall_cells": int(np.count_nonzero(maze == 1)),
        }

    def save_maze(self, maze_matrix: Any, save_path: Any,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix to a .npy file with optional metadata.

        Returns:
            dict with success, file_path, file_size (bytes), metadata_path, error.
        """
        result: Dict[str, Any] = {"success": False, "file_path": None, "file_size": 0,
                                  "metadata_path": None, "error": None}
        try:
            path = self._resolve_path(save_path)
        except ValueError as exc:
            result["error"] = str(exc)
            return result
        if metadata is not None and not isinstance(metadata, dict):
            result["error"] = "metadata must be a dict or None"
            return result

        report = MazeValidator(check_connectivity=False).validate(maze_matrix)
        if not report["valid"]:
            result["error"] = "Cannot save invalid maze: " + "; ".join(report["error_messages"])
            return result

        maze = np.asarray(maze_matrix, dtype=np.uint8)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            meta = self._derive_metadata(maze)
            meta["saved_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            if metadata:
                meta["user_metadata"] = metadata
            meta_path = self._meta_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
            file_size = os.path.getsize(path)
        except OSError as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result

        result.update({"success": True, "file_path": path, "file_size": int(file_size),
                       "metadata_path": meta_path})
        return result

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze from a .npy file, validating format and integrity.

        Returns:
            dict with success, maze_matrix, metadata, error.
        """
        result: Dict[str, Any] = {"success": False, "maze_matrix": None,
                                  "metadata": None, "error": None}
        try:
            path = self._resolve_path(load_path)
        except ValueError as exc:
            result["error"] = str(exc)
            return result
        if not os.path.isfile(path):
            result["error"] = f"file not found: {path}"
            return result
        try:
            maze = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"file is not a valid .npy file: {exc}"
            return result
        if not isinstance(maze, np.ndarray):
            result["error"] = "file does not contain a single numpy array"
            return result

        report = MazeValidator(check_connectivity=False).validate(maze)
        if not report["valid"]:
            result["error"] = "integrity check failed: " + "; ".join(report["error_messages"])
            return result

        metadata = self._derive_metadata(maze)
        meta_path = self._meta_path(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    if "shape" in stored and list(stored["shape"]) != metadata["shape"]:
                        result["error"] = "integrity check failed: stored shape does not match data"
                        return result
                    metadata.update(stored)
                else:
                    metadata["metadata_warning"] = "metadata file is not a JSON object"
            except (OSError, json.JSONDecodeError) as exc:
                metadata["metadata_warning"] = f"could not parse metadata: {exc}"

        result.update({"success": True, "maze_matrix": maze, "metadata": metadata})
        return result
