"""Saving and loading of maze matrices with JSON metadata sidecar files."""

import json
import os
import time

import numpy as np

from config import MAZE_FILE_EXTENSION, METADATA_FILE_EXTENSION
from maze_utils import ensure_maze_array, open_cells_count
from maze_validator import MazeValidator


class DataManager:
    """Persist maze matrices as .npy files with .json metadata."""

    def __init__(self):
        self._validator = MazeValidator()

    @staticmethod
    def _save_failure(message):
        return {"success": False, "path": None, "metadata_path": None, "error": message}

    @staticmethod
    def _load_failure(message):
        return {
            "success": False,
            "status": "failed",
            "maze_matrix": None,
            "metadata": {},
            "valid": False,
            "connected": False,
            "errors": [message],
            "error": message,
        }

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Args:
            maze_matrix: Maze matrix to save.
            save_path: Destination path; ".npy" is appended if missing.
            metadata: Optional dict stored alongside the maze in a .json sidecar.

        Returns:
            dict: success, path, metadata_path, error.
        """
        try:
            maze = ensure_maze_array(maze_matrix)
        except ValueError as exc:
            return self._save_failure(str(exc))
        if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
            return self._save_failure("save_path must be a non-empty string or path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dictionary or None")

        path = os.fspath(save_path)
        if not path.endswith(MAZE_FILE_EXTENSION):
            path += MAZE_FILE_EXTENSION
        meta_path = os.path.splitext(path)[0] + METADATA_FILE_EXTENSION

        open_count = open_cells_count(maze)
        record = {
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "open_cells": open_count,
            "wall_cells": int(maze.size - open_count),
            "dtype": "uint8",
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "user_metadata": metadata if metadata is not None else {},
        }
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze.astype(np.uint8))
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, default=str)
        except (OSError, ValueError, TypeError) as exc:
            return self._save_failure(f"failed to save maze to {path}: {exc}")
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load_maze(self, load_path):
        """Load and validate a .npy maze file.

        Returns:
            dict: success, status ("success" or "failed"), maze_matrix (uint8 ndarray or None),
            valid (bool), connected (bool), errors (list of str), metadata (dict with
            auto-parsed info, validation report and sidecar data), error (str or None).
        """
        if not isinstance(load_path, (str, os.PathLike)) or not os.fspath(load_path).strip():
            return self._load_failure("load_path must be a non-empty string or path")
        path = os.fspath(load_path)
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        if os.path.splitext(path)[1].lower() != MAZE_FILE_EXTENSION:
            return self._load_failure(
                f"unsupported file format for {path}; expected a {MAZE_FILE_EXTENSION} file"
            )
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:  # integrity failures surface as many exception types
            return self._load_failure(f"file is corrupted or not a valid numpy file: {exc}")

        original_dtype = str(data.dtype) if isinstance(data, np.ndarray) else "unknown"
        try:
            maze = ensure_maze_array(data)
        except ValueError as exc:
            return self._load_failure(f"invalid maze data in {path}: {exc}")

        maze = maze.astype(np.uint8)
        metadata = self._parse_metadata(maze, path, original_dtype)
        validation = self._validator.validate(maze)
        metadata["validation"] = validation
        return {
            "success": True,
            "status": "success",
            "maze_matrix": maze,
            "metadata": metadata,
            "valid": validation["valid"],
            "connected": validation["connected"],
            "errors": list(validation["errors"]),
            "error": None,
        }

    @staticmethod
    def _parse_metadata(maze, path, original_dtype):
        open_count = open_cells_count(maze)
        metadata = {
            "file": path,
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "dtype": original_dtype,
            "open_cells": open_count,
            "wall_cells": int(maze.size - open_count),
            "source_metadata": {},
        }
        meta_path = os.path.splitext(path)[0] + METADATA_FILE_EXTENSION
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata["source_metadata"] = loaded
                else:
                    metadata["source_metadata_error"] = "metadata file is not a JSON object"
            except (OSError, ValueError) as exc:
                metadata["source_metadata_error"] = f"could not read metadata: {exc}"
        return metadata
