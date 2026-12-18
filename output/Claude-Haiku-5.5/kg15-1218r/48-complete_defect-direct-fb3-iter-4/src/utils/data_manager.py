"""Maze data persistence: save/load .npy matrices with JSON metadata."""

import datetime
import json
import os

import numpy as np

from maze_validator import MazeValidator, normalize_maze


class DataManager:
    """Saves and loads maze matrices. Metadata is stored in a sidecar .json file."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix as .npy plus a .json metadata file.

        Args:
            maze_matrix: Maze matrix to save.
            save_path: Destination path; ".npy" is appended if missing.
            metadata: Optional dict of extra metadata.

        Returns:
            dict with success (bool), error (str or None), path and metadata_path.
        """
        failure = {"success": False, "path": None, "metadata_path": None}
        try:
            maze = normalize_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return dict(failure, error=f"cannot save invalid maze: {exc}")
        if not isinstance(save_path, str) or not save_path.strip():
            return dict(failure, error="save_path must be a non-empty string")
        if metadata is not None and not isinstance(metadata, dict):
            return dict(failure, error="metadata must be a dict or None")

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        meta_path = os.path.splitext(path)[0] + ".json"
        record = {
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "dtype": "uint8",
            "open_cells": int(np.count_nonzero(maze == 0)),
            "wall_cells": int(np.count_nonzero(maze == 1)),
            "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "user_metadata": metadata or {},
        }
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, default=str)
        except OSError as exc:
            return dict(failure, error=f"cannot write maze data: {exc}")
        return {"success": True, "error": None, "path": path, "metadata_path": meta_path}

    def load_maze(self, load_path):
        """Load a maze from a .npy file, validating format and content.

        Returns:
            dict with success (bool), error (str or None), maze_matrix
            (uint8 ndarray or None), metadata (dict, auto-parsed) and
            validation (MazeValidator result, or None on failure).
        """
        failure = {"success": False, "maze_matrix": None, "metadata": {}, "validation": None}
        if not isinstance(load_path, str) or not load_path.strip():
            return dict(failure, error="load_path must be a non-empty string")
        if not load_path.lower().endswith(".npy"):
            return dict(failure, error=f"unsupported file format for '{load_path}'; expected .npy")
        if not os.path.isfile(load_path):
            return dict(failure, error=f"file not found: '{load_path}'")
        try:
            raw = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return dict(failure, error=f"file is corrupted or not a valid .npy file: {exc}")
        try:
            maze = normalize_maze(raw)
        except (TypeError, ValueError) as exc:
            return dict(failure, error=f"loaded data is not a valid maze: {exc}")

        metadata = {
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "open_cells": int(np.count_nonzero(maze == 0)),
            "wall_cells": int(np.count_nonzero(maze == 1)),
            "source_path": load_path,
        }
        metadata.update(self._read_sidecar(load_path))
        validation = MazeValidator().validate(maze)
        return {
            "success": True,
            "error": None,
            "maze_matrix": maze,
            "metadata": metadata,
            "validation": validation,
        }

    @staticmethod
    def _read_sidecar(load_path):
        """Parse the optional sidecar .json metadata file; return {} if absent or broken."""
        meta_path = os.path.splitext(load_path)[0] + ".json"
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {"metadata_warning": f"could not parse metadata file '{meta_path}'"}
        return data if isinstance(data, dict) else {}
