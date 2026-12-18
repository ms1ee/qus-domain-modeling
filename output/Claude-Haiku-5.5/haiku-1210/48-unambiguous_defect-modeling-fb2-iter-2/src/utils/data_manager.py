"""Maze persistence: saving and loading .npy files with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from algorithms._common import validate_grid


class DataManager:
    """Saves and loads mazes as .npy files.

    Metadata is stored in a sidecar .json file next to the .npy file.
    If a Config is given, its 'data_dir' setting is used as the base directory
    for relative paths.
    """

    def __init__(self, config=None):
        self.config = config
        self.save_path = None
        self.load_path = None
        self.data_dir = config.get("data_dir") if config is not None else None

    def _resolve(self, path):
        if self.data_dir and not os.path.isabs(path):
            return os.path.join(self.data_dir, path)
        return path

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix.

        Args:
            maze_matrix: 2D numeric matrix of 0/1 values.
            save_path: path ending with '.npy'.
            metadata: optional dict with keys algorithm, properties.

        Returns dict with keys: saved, path, metadata_path, error.
        """
        try:
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            if not save_path.endswith(".npy"):
                raise ValueError("save_path must end with '.npy'")
            grid = validate_grid(maze_matrix)
            meta = self._build_metadata(grid, metadata)
            path = self._resolve(save_path)
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, grid, allow_pickle=False)
            meta_path = os.path.splitext(path)[0] + ".json"
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
            self.save_path = path
            return {"saved": True, "path": path, "metadata_path": meta_path, "error": None}
        except Exception as exc:  # noqa: BLE001 - report instead of crashing
            return {"saved": False, "path": None, "metadata_path": None,
                    "error": f"failed to save maze: {exc}"}

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata (if present).

        Returns dict with keys: loaded, maze_matrix, metadata, error.
        """
        try:
            if not isinstance(load_path, str) or not load_path.strip():
                raise ValueError("load_path must be a non-empty string")
            path = self._resolve(load_path)
            if not path.endswith(".npy"):
                raise ValueError("load_path must point to a '.npy' file")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            raw = np.load(path, allow_pickle=False)
            grid = validate_grid(raw)
            metadata = self._load_metadata(path)
            self.load_path = path
            return {"loaded": True, "maze_matrix": grid, "metadata": metadata, "error": None}
        except Exception as exc:  # noqa: BLE001
            return {"loaded": False, "maze_matrix": None, "metadata": None,
                    "error": f"failed to load maze: {exc}"}

    @staticmethod
    def _build_metadata(grid, metadata):
        meta_in = metadata if metadata is not None else {}
        if not isinstance(meta_in, dict):
            raise ValueError("metadata must be a dict")
        props = meta_in.get("properties", {}) or {}
        if not isinstance(props, dict):
            raise ValueError("metadata 'properties' must be a dict")
        props = dict(props)
        props.setdefault("rows", int(grid.shape[0]))
        props.setdefault("cols", int(grid.shape[1]))
        return {
            "algorithm": str(meta_in.get("algorithm", "unknown")),
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "properties": props,
        }

    @staticmethod
    def _load_metadata(npy_path):
        meta_path = os.path.splitext(npy_path)[0] + ".json"
        if not os.path.isfile(meta_path):
            return None
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None
