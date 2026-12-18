"""Maze persistence: .npy matrix files with JSON metadata sidecars."""

import json
import os
import time

import numpy as np

from algorithms.common import check_matrix

META_SUFFIX = ".meta.json"


def _error(message):
    return {"success": False, "error_message": message}


class MazeDataManager:
    """Saves and loads maze matrices and their metadata."""

    def __init__(self, base_dir=None):
        self.base_dir = base_dir
        self.save_path = None
        self.load_path = None

    def _resolve(self, path):
        resolved = str(path)
        if self.base_dir and not os.path.isabs(resolved):
            resolved = os.path.join(self.base_dir, resolved)
        return resolved

    @staticmethod
    def _meta_path(npy_path):
        return os.path.splitext(npy_path)[0] + META_SUFFIX

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze as .npy plus a JSON metadata file.

        Returns a dict with keys success, save_path, metadata_path, error_message.
        """
        try:
            maze, error = check_matrix(maze_matrix)
            if error is not None:
                return {"success": False, "save_path": None, "metadata_path": None,
                        "error_message": error}
            if metadata is not None and not isinstance(metadata, dict):
                return {"success": False, "save_path": None, "metadata_path": None,
                        "error_message": "metadata must be a dictionary or None"}
            if not isinstance(save_path, (str, os.PathLike)) or not str(save_path):
                return {"success": False, "save_path": None, "metadata_path": None,
                        "error_message": "save_path must be a non-empty string"}

            path = self._resolve(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            np.save(path, maze)

            meta = {
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "open_cells": int(np.count_nonzero(maze == 0)),
                "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            meta.update(metadata or {})
            meta_path = self._meta_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            self.save_path = path
            return {"success": True, "save_path": path, "metadata_path": meta_path,
                    "error_message": None}
        except (OSError, TypeError, ValueError) as exc:
            return {"success": False, "save_path": None, "metadata_path": None,
                    "error_message": f"failed to save maze: {exc}"}

    def load_maze(self, load_path):
        """Load a maze .npy file and its metadata when present.

        Returns a dict with keys success, maze_matrix, metadata, load_path,
        error_message. Connectivity is not checked here; use MazeValidator.
        """
        try:
            if not isinstance(load_path, (str, os.PathLike)) or not str(load_path):
                return {"success": False, "maze_matrix": None, "metadata": None,
                        "load_path": None, "error_message": "load_path must be a non-empty string"}
            path = self._resolve(load_path)
            if not os.path.isfile(path):
                return {"success": False, "maze_matrix": None, "metadata": None,
                        "load_path": path, "error_message": f"file not found: {path}"}
            if not path.lower().endswith(".npy"):
                return {"success": False, "maze_matrix": None, "metadata": None,
                        "load_path": path,
                        "error_message": "unsupported file format; expected a .npy file"}
            try:
                raw = np.load(path, allow_pickle=False)
            except (OSError, ValueError, EOFError) as exc:
                return {"success": False, "maze_matrix": None, "metadata": None,
                        "load_path": path, "error_message": f"could not read .npy file: {exc}"}

            maze, error = check_matrix(raw)
            if error is not None:
                return {"success": False, "maze_matrix": None, "metadata": None,
                        "load_path": path, "error_message": f"invalid maze data: {error}"}

            metadata = {}
            meta_path = self._meta_path(path)
            if os.path.isfile(meta_path):
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if not isinstance(loaded, dict):
                    return {"success": False, "maze_matrix": None, "metadata": None,
                            "load_path": path,
                            "error_message": "metadata file must contain a JSON object"}
                metadata = loaded

            self.load_path = path
            return {"success": True, "maze_matrix": maze, "metadata": metadata,
                    "load_path": path, "error_message": None}
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "maze_matrix": None, "metadata": None,
                    "load_path": load_path, "error_message": f"failed to load maze: {exc}"}
