"""Maze data persistence: .npy matrices with JSON metadata sidecar files."""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from algorithms.common import PATH_VALUE, validate_maze
from maze_validator import MazeValidator

META_SUFFIX = ".meta.json"
FORMAT_VERSION = 1


class DataManager:
    """Saves and loads maze matrices in numpy (.npy) format."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        The metadata is written to a sidecar file named ``<stem>.meta.json``
        next to the ``.npy`` file.

        Args:
            maze_matrix: maze matrix (0/1 values).
            save_path: destination path; ``.npy`` is appended if no suffix is given.
            metadata: optional dict of extra metadata.

        Returns:
            dict with success, error, path and metadata_path.
        """
        def fail(message):
            return {"success": False, "error": message, "path": None, "metadata_path": None}

        try:
            maze = validate_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return fail(str(exc))
        if metadata is not None and not isinstance(metadata, dict):
            return fail("metadata must be a dict or None")
        if save_path is None or str(save_path).strip() == "":
            return fail("save_path must be a non-empty path")

        path = Path(save_path)
        if path.suffix == "":
            path = path.with_suffix(".npy")
        elif path.suffix.lower() != ".npy":
            return fail(f"save_path must have a .npy extension, got {path.suffix!r}")

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            meta = self._build_metadata(maze)
            if metadata:
                meta["custom"] = metadata
            meta_path = self._meta_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return fail(f"could not write maze data: {exc}")

        return {
            "success": True,
            "error": None,
            "path": str(path),
            "metadata_path": str(meta_path),
        }

    def load_maze(self, load_path):
        """Load a .npy maze file, validate its integrity and parse its metadata.

        Returns:
            dict with success, load_status ("success" or "failed"), error,
            maze_matrix (uint8 ndarray or None) and metadata (dict or None).
        """
        def fail(message):
            return {
                "success": False,
                "load_status": "failed",
                "error": message,
                "maze_matrix": None,
                "metadata": None,
            }

        if load_path is None or str(load_path).strip() == "":
            return fail("load_path must be a non-empty path")
        path = Path(load_path)
        if not path.exists():
            return fail(f"file not found: {path}")
        if not path.is_file():
            return fail(f"path is not a file: {path}")
        if path.suffix.lower() != ".npy":
            return fail(f"unsupported file format {path.suffix!r}; expected .npy")

        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:
            return fail(f"could not read numpy file (corrupted or invalid format): {exc}")
        if not isinstance(data, np.ndarray):
            return fail("file does not contain a single numpy array")

        try:
            maze = validate_maze(data)
        except (TypeError, ValueError) as exc:
            return fail(f"integrity check failed: {exc}")

        metadata = self._read_sidecar(path)
        if metadata is None:
            metadata = self._build_metadata(maze)
            metadata["source"] = "derived"
        else:
            metadata["source"] = "sidecar"

        return {
            "success": True,
            "load_status": "success",
            "error": None,
            "maze_matrix": maze,
            "metadata": metadata,
        }

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze file and run the full MazeValidator checks on it.

        Returns:
            dict: load result keys plus ``validation`` (MazeValidator result).
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            loaded["validation"] = None
            return loaded
        loaded["validation"] = MazeValidator().validate(
            loaded["maze_matrix"], start_point, end_point
        )
        return loaded

    @staticmethod
    def _meta_path(path):
        return path.with_name(path.stem + META_SUFFIX)

    def _read_sidecar(self, path):
        meta_path = self._meta_path(path)
        if not meta_path.is_file():
            return None
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _build_metadata(maze):
        total = int(maze.size)
        open_cells = int(np.count_nonzero(maze == PATH_VALUE))
        return {
            "format_version": FORMAT_VERSION,
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "dtype": str(maze.dtype),
            "open_cells": open_cells,
            "wall_cells": total - open_cells,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
