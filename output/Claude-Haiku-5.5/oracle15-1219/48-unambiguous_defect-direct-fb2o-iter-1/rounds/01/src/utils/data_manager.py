"""Saving, loading and validating maze data (.npy matrix + .json metadata)."""

import json
import os

import numpy as np

import config
from maze_validator import MazeValidator, coerce_maze


def _json_default(value):
    """Convert numpy types to JSON-serialisable Python objects."""
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"object of type {type(value).__name__} is not JSON serialisable")


def _resolve_save_path(save_path):
    """Return a save path ending in .npy; raise on invalid input."""
    if not isinstance(save_path, (str, os.PathLike)):
        raise TypeError("save_path must be a string or path-like object")
    path = os.fspath(save_path)
    if not path.strip():
        raise ValueError("save_path must not be empty")
    root, ext = os.path.splitext(path)
    if ext == "":
        path = root + config.MAZE_FILE_EXTENSION
    elif ext.lower() != config.MAZE_FILE_EXTENSION:
        raise ValueError(f"save_path must end with '{config.MAZE_FILE_EXTENSION}', got '{ext}'")
    return path


def _metadata_path_for(maze_path):
    """Return the JSON sidecar path for a .npy maze path."""
    return os.path.splitext(maze_path)[0] + config.METADATA_FILE_EXTENSION


class DataManager:
    """Maze persistence: matrices as .npy, metadata as a .json sidecar file."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Args:
            maze_matrix: 2-D array with 0/1 values.
            save_path: Destination path (.npy; extension added if missing).
            metadata: Optional dict of JSON-serialisable information.

        Returns:
            dict with success (bool), path, metadata_path, error (str or None).
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            maze = coerce_maze(maze_matrix)
            path = _resolve_save_path(save_path)
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            payload = {
                "format_version": config.FORMAT_VERSION,
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "metadata": metadata or {},
            }
            text = json.dumps(payload, default=_json_default, indent=2)

            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze)
            meta_path = _metadata_path_for(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
            return result

        result.update({"success": True, "path": path, "metadata_path": meta_path})
        return result

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata.

        Returns:
            dict with success (bool), maze_matrix (ndarray or None),
            metadata (dict), error (str or None).
        """
        result = {"success": False, "maze_matrix": None, "metadata": {}, "error": None}
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                raise TypeError("load_path must be a string or path-like object")
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"maze file not found: {path}")
            if os.path.splitext(path)[1].lower() != config.MAZE_FILE_EXTENSION:
                raise ValueError(f"maze file must have a '{config.MAZE_FILE_EXTENSION}' extension")
            try:
                raw = np.load(path, allow_pickle=False)
            except (ValueError, OSError) as exc:
                raise ValueError(f"cannot read maze file: {exc}") from exc
            maze = coerce_maze(raw)

            metadata = {}
            meta_path = _metadata_path_for(path)
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        payload = json.load(handle)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"metadata file is not valid JSON: {exc}") from exc
                if not isinstance(payload, dict):
                    raise ValueError("metadata file must contain a JSON object")
                metadata = payload.get("metadata", {})
                if not isinstance(metadata, dict):
                    raise ValueError("metadata entry must be a JSON object")
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
            return result

        result.update({"success": True, "maze_matrix": maze, "metadata": metadata})
        return result

    def load_and_validate(self, load_path):
        """Load a maze file and run full validation on its matrix.

        Returns:
            dict with keys of load_maze plus validation (dict from MazeValidator).
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            loaded["validation"] = None
            return loaded
        loaded["validation"] = MazeValidator().validate(loaded["maze_matrix"])
        return loaded
