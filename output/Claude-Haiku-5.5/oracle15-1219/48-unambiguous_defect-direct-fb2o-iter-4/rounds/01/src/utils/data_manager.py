"""Maze persistence: .npy matrix files with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from config import DEFAULT_CONFIG, PATH
from maze_validator import MazeValidator, to_maze_array


def _clean_path(value):
    """Return a non-empty string path or None."""
    if not isinstance(value, (str, os.PathLike)):
        return None
    text = os.fspath(value)
    if not isinstance(text, str) or not text.strip():
        return None
    return text


def _metadata_path(npy_path):
    return os.path.splitext(npy_path)[0] + DEFAULT_CONFIG["metadata_suffix"]


class DataManager:
    """Saves, loads and validates maze files."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to a .npy file with a JSON metadata sidecar.

        Args:
            maze_matrix: Maze matrix to save.
            save_path: Destination path (".npy" is appended when missing).
            metadata: Optional dict stored alongside the maze.

        Returns:
            dict: success, path, metadata_path, error.
        """
        try:
            maze = to_maze_array(maze_matrix)
        except ValueError as exc:
            return self._save_failure(str(exc))
        path = _clean_path(save_path)
        if path is None:
            return self._save_failure("save_path must be a non-empty string or path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dict or None")
        if not path.lower().endswith(".npy"):
            path += ".npy"

        meta = dict(metadata or {})
        meta.update({
            "shape": list(maze.shape),
            "open_cells": int(np.count_nonzero(maze == PATH)),
            "format": "npy",
            "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
        })
        meta_path = _metadata_path(path)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            return self._save_failure(f"failed to save maze: {exc}")
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load_maze(self, load_path):
        """Load a maze from a .npy file and its optional metadata sidecar.

        Returns:
            dict: success, maze_matrix (uint8 ndarray or None), metadata (dict), error.
        """
        path = _clean_path(load_path)
        if path is None:
            return self._load_failure("load_path must be a non-empty string or path")
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        try:
            raw = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return self._load_failure(f"cannot read maze file '{path}': {exc}")
        try:
            maze = to_maze_array(raw)
        except ValueError as exc:
            return self._load_failure(f"invalid maze file '{path}': {exc}")

        metadata = {}
        meta_path = _metadata_path(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata = loaded
            except (OSError, ValueError):
                metadata = {"warning": f"metadata file '{meta_path}' could not be parsed"}
        return {"success": True, "maze_matrix": maze, "metadata": metadata, "error": None}

    def validate_file(self, load_path, start_point=None, end_point=None):
        """Load a maze file without format restrictions and run MazeValidator on it.

        Useful for checks such as connectivity of evaluation/inputs/disconnected_maze.npy.

        Returns:
            dict: MazeValidator result ('valid', 'errors', 'message', 'info') plus 'source'.
        """
        path = _clean_path(load_path)
        if path is None or not os.path.isfile(path):
            message = f"file not found: {load_path!r}"
            return {"valid": False, "errors": [message], "message": message, "info": {}, "source": load_path}
        try:
            raw = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            message = f"cannot read maze file '{path}': {exc}"
            return {"valid": False, "errors": [message], "message": message, "info": {}, "source": path}
        result = MazeValidator().validate(raw, start_point, end_point)
        result["source"] = path
        return result

    @staticmethod
    def _save_failure(message):
        return {"success": False, "path": None, "metadata_path": None, "error": message}

    @staticmethod
    def _load_failure(message):
        return {"success": False, "maze_matrix": None, "metadata": {}, "error": message}
