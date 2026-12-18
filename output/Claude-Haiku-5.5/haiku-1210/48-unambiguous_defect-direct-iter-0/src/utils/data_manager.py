"""Maze data persistence: save and load .npy mazes with JSON metadata."""

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from algorithms.common import check_maze_matrix
from config import MAZE_FILE_EXTENSION, METADATA_FILE_EXTENSION, PATH


class DataManager:
    """Save and load maze matrices in numpy binary (.npy) format."""

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message}

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to a .npy file with a JSON metadata sidecar.

        Args:
            maze_matrix: numpy.ndarray or nested list (0 = path, 1 = wall).
            save_path: Destination path; ".npy" is appended if missing.
            metadata: Optional JSON-serialisable dict.

        Returns:
            dict with keys success, save_path, metadata_path, metadata, error.
        """
        try:
            maze = check_maze_matrix(maze_matrix)
        except ValueError as exc:
            return self._failure(str(exc))
        if save_path is None or str(save_path).strip() == "":
            return self._failure("save_path must be a non-empty path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dictionary or None")

        path = Path(save_path)
        if path.suffix.lower() != MAZE_FILE_EXTENSION:
            path = path.parent / (path.name + MAZE_FILE_EXTENSION)

        meta = {
            "rows": int(maze.shape[0]),
            "cols": int(maze.shape[1]),
            "open_cells": int(np.count_nonzero(maze == PATH)),
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        }
        if metadata:
            meta.update(metadata)
        try:
            json.dumps(meta)
        except (TypeError, ValueError) as exc:
            return self._failure(f"metadata must be JSON serializable: {exc}")

        meta_path = path.with_suffix(METADATA_FILE_EXTENSION)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2)
        except OSError as exc:
            return self._failure(f"Could not save maze to {path}: {exc}")

        return {
            "success": True,
            "save_path": str(path),
            "metadata_path": str(meta_path),
            "metadata": meta,
            "error": None,
        }

    def load_maze(self, load_path):
        """Load a maze saved with save_maze (or any valid .npy maze file).

        Args:
            load_path: Path to a .npy file.

        Returns:
            dict with keys success, maze_matrix (numpy.ndarray uint8 or None),
            metadata (dict), load_path, error.
        """
        if load_path is None or str(load_path).strip() == "":
            return self._failure("load_path must be a non-empty path")
        path = Path(load_path)
        if not path.exists():
            return self._failure(f"File not found: {path}")
        if not path.is_file():
            return self._failure(f"Path is not a file: {path}")
        if path.suffix.lower() != MAZE_FILE_EXTENSION:
            return self._failure(f"Unsupported file format '{path.suffix}'; expected .npy")
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._failure(f"Could not read maze file {path}: {exc}")
        try:
            maze = check_maze_matrix(data)
        except ValueError as exc:
            return self._failure(f"Loaded data is not a valid maze: {exc}")

        metadata = {}
        meta_path = path.with_suffix(METADATA_FILE_EXTENSION)
        if meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                return self._failure(f"Could not read metadata file {meta_path}: {exc}")
            if not isinstance(loaded, dict):
                return self._failure("Metadata file must contain a JSON object")
            metadata = loaded

        return {
            "success": True,
            "maze_matrix": maze,
            "metadata": metadata,
            "load_path": str(path),
            "error": None,
        }
