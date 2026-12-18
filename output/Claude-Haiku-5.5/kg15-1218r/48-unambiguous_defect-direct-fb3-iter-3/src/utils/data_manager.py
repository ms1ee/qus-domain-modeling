"""Saving, loading and validating maze data files (.npy with .json metadata)."""

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from algorithms.common import as_maze_array
from config import MAZE_FILE_EXTENSION, METADATA_FILE_EXTENSION
from maze_validator import MazeValidator


class DataManager:
    """Manage maze persistence. A maze is stored as <name>.npy and its metadata
    as <name>.json next to it."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Returns:
            dict with success, path, metadata_path, message.
        """
        def fail(msg):
            return {"success": False, "path": None, "metadata_path": None,
                    "message": f"Save failed: {msg}"}

        try:
            maze = as_maze_array(maze_matrix)
        except ValueError as exc:
            return fail(str(exc))
        if save_path is None or not str(save_path).strip():
            return fail("save_path must be a non-empty path")
        if metadata is not None and not isinstance(metadata, dict):
            return fail("metadata must be a dictionary or None")

        path = Path(save_path)
        if path.suffix == "":
            path = path.with_suffix(MAZE_FILE_EXTENSION)
        if path.suffix.lower() != MAZE_FILE_EXTENSION:
            return fail(f"save_path must use the {MAZE_FILE_EXTENSION} extension")

        info = {
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "dtype": "uint8",
            "open_cells": int(np.sum(maze == 0)),
            "wall_cells": int(np.sum(maze == 1)),
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        }
        if metadata:
            info.update(metadata)

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze)
            meta_path = path.with_suffix(METADATA_FILE_EXTENSION)
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(info, fh, indent=2, default=str)
        except OSError as exc:
            return fail(f"file system error: {exc}")

        return {
            "success": True,
            "path": str(path),
            "metadata_path": str(meta_path),
            "message": f"Maze of shape {tuple(maze.shape)} saved to {path}",
        }

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata (if present).

        Returns:
            dict with success, maze_matrix (numpy.ndarray or None), metadata (dict),
            message.
        """
        def fail(msg):
            return {"success": False, "maze_matrix": None, "metadata": {},
                    "message": f"Load failed: {msg}"}

        if load_path is None or not str(load_path).strip():
            return fail("load_path must be a non-empty path")
        path = Path(load_path)
        if not path.exists():
            return fail(f"file not found: {path}")
        if not path.is_file():
            return fail(f"path is not a file: {path}")
        if path.suffix.lower() != MAZE_FILE_EXTENSION:
            return fail(f"unsupported file format '{path.suffix}', expected {MAZE_FILE_EXTENSION}")
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return fail(f"cannot read numpy file: {exc}")
        if not isinstance(data, np.ndarray):
            return fail("file does not contain a single maze array")
        try:
            maze = as_maze_array(data)
        except ValueError as exc:
            return fail(f"invalid maze data: {exc}")

        metadata = {}
        message = f"Loaded maze of shape {tuple(maze.shape)} from {path}"
        meta_path = path.with_suffix(METADATA_FILE_EXTENSION)
        if meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as fh:
                    metadata = json.load(fh)
            except (OSError, json.JSONDecodeError) as exc:
                message += f" (metadata ignored: {exc})"
        return {"success": True, "maze_matrix": maze, "metadata": metadata,
                "message": message}

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze file and run full validation on it.

        Returns:
            dict with success, valid, errors, error_message, maze_matrix, metadata, message.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {
                "success": False,
                "valid": False,
                "errors": [loaded["message"]],
                "error_message": loaded["message"],
                "maze_matrix": None,
                "metadata": {},
                "message": loaded["message"],
            }
        validation = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        return {
            "success": True,
            "valid": validation["valid"],
            "errors": validation["errors"],
            "error_message": validation["error_message"],
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
            "message": loaded["message"] if validation["valid"]
            else f"Validation failed: {validation['error_message']}",
        }
