"""Saving and loading mazes as .npy files with optional JSON metadata."""

import json
from pathlib import Path

import numpy as np

import config
from algorithms.common import as_maze
from maze_validator import MazeValidator


def _json_default(obj):
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"object of type {type(obj).__name__} is not JSON serializable")


class DataManager:
    """Persists maze matrices (.npy) and metadata (.json sidecar)."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to save_path (.npy; suffix added when missing).

        Metadata (dict or None) is written to a .json file with the same stem.
        Returns dict with success, maze_path, metadata_path and error.
        """
        try:
            maze = as_maze(maze_matrix)
            path = self._resolve_maze_path(save_path)
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)

            meta = dict(metadata or {})
            meta.setdefault("shape", list(maze.shape))
            meta_path = path.with_suffix(config.METADATA_SUFFIX)
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2, default=_json_default)
            return {
                "success": True,
                "maze_path": str(path),
                "metadata_path": str(meta_path),
                "error": None,
            }
        except (ValueError, TypeError, OSError) as exc:
            return {"success": False, "maze_path": None, "metadata_path": None, "error": str(exc)}

    def load_maze(self, load_path):
        """Load a maze from a .npy file and its optional .json metadata.

        The maze is format-checked on load; connectivity and other rules are
        reported in the 'validation' entry (a disconnected maze still loads).
        Returns dict with success, maze_matrix, metadata, validation and error.
        """
        try:
            path = Path(self._check_path_type(load_path))
            if not path.is_file():
                raise ValueError(f"file not found: {path}")
            if path.suffix != config.MAZE_SUFFIX:
                raise ValueError(f"maze files must use the {config.MAZE_SUFFIX} extension")
            try:
                raw = np.load(path, allow_pickle=False)
            except (ValueError, OSError) as exc:
                raise ValueError(f"file is not a valid .npy array: {exc}") from exc
            maze = as_maze(raw)

            metadata = {}
            meta_path = path.with_suffix(config.METADATA_SUFFIX)
            if meta_path.is_file():
                try:
                    with open(meta_path, "r", encoding="utf-8") as fh:
                        metadata = json.load(fh)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"metadata file is not valid JSON: {exc}") from exc
                if not isinstance(metadata, dict):
                    raise ValueError("metadata file must contain a JSON object")

            validation = MazeValidator().validate(maze)
            return {
                "success": True,
                "maze_matrix": maze,
                "metadata": metadata,
                "validation": validation,
                "error": None,
            }
        except (ValueError, TypeError, OSError) as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "metadata": {},
                "validation": None,
                "error": str(exc),
            }

    @staticmethod
    def _check_path_type(value):
        if isinstance(value, Path):
            return value
        if isinstance(value, str) and value.strip():
            return value
        raise ValueError("path must be a non-empty string or pathlib.Path")

    def _resolve_maze_path(self, save_path):
        path = Path(self._check_path_type(save_path))
        if path.suffix == "":
            path = path.with_suffix(config.MAZE_SUFFIX)
        if path.suffix != config.MAZE_SUFFIX:
            raise ValueError(f"maze files must use the {config.MAZE_SUFFIX} extension")
        return path
