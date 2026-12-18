"""Maze persistence: .npy matrices with .json metadata sidecar files."""

import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import coerce_maze_matrix

MAZE_EXTENSION = ".npy"
METADATA_EXTENSION = ".json"
FORMAT_VERSION = 1


class DataManager:
    """Save and load mazes. Metadata is stored next to the maze in a .json file."""

    def __init__(self):
        self.save_path: Optional[str] = None
        self.load_path: Optional[str] = None
        self.load_status: str = "not_loaded"

    def save_maze(self, maze_matrix: Any, save_path: str,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix and optional metadata.

        Returns a dict with keys: success, save_path, metadata_path, error.
        """
        try:
            maze = coerce_maze_matrix(maze_matrix)
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            maze_file = self._maze_path(save_path)
            meta_file = self._metadata_path(maze_file)
            directory = os.path.dirname(os.path.abspath(maze_file))
            os.makedirs(directory, exist_ok=True)
            np.save(maze_file, maze, allow_pickle=False)
            payload = {
                "format_version": FORMAT_VERSION,
                "rows": int(maze.shape[0]),
                "columns": int(maze.shape[1]),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
                "metadata": metadata or {},
            }
            with open(meta_file, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, default=str)
        except (ValueError, OSError, TypeError) as exc:
            return {"success": False, "save_path": None, "metadata_path": None,
                    "error": f"failed to save maze: {exc}"}
        self.save_path = maze_file
        return {"success": True, "save_path": maze_file, "metadata_path": meta_file,
                "error": None}

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a maze matrix and its metadata.

        Returns a dict with keys: maze_matrix, metadata, load_status, error.
        """
        self.load_path = load_path
        try:
            maze_file = self._maze_path(load_path)
            if not os.path.isfile(maze_file):
                raise FileNotFoundError(f"maze file not found: {maze_file}")
            raw = np.load(maze_file, allow_pickle=False)
            maze = coerce_maze_matrix(raw)
            metadata: Dict[str, Any] = {}
            meta_file = self._metadata_path(maze_file)
            if os.path.isfile(meta_file):
                with open(meta_file, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if isinstance(payload, dict) and isinstance(payload.get("metadata"), dict):
                    metadata = payload["metadata"]
        except (ValueError, OSError, TypeError, KeyError) as exc:
            self.load_status = "failed"
            return {"maze_matrix": None, "metadata": {}, "load_status": "failed",
                    "error": f"failed to load maze: {exc}"}
        self.load_status = "success"
        return {"maze_matrix": maze, "metadata": metadata, "load_status": "success",
                "error": None}

    @staticmethod
    def _maze_path(path: Any) -> str:
        if not isinstance(path, str) or not path.strip():
            raise ValueError("path must be a non-empty string")
        root, ext = os.path.splitext(path)
        if ext == "":
            return path + MAZE_EXTENSION
        if ext.lower() != MAZE_EXTENSION:
            raise ValueError(f"unsupported maze file extension '{ext}', use '.npy'")
        return path

    @staticmethod
    def _metadata_path(maze_file: str) -> str:
        return os.path.splitext(maze_file)[0] + METADATA_EXTENSION
