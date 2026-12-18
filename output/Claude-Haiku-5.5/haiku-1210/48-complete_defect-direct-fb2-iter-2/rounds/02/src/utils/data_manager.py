"""Saving and loading of maze matrices with JSON metadata."""

import json
import os
import time

import numpy as np

from config import MAZE_FILE_EXTENSION, METADATA_FILE_EXTENSION, OPEN_VALUE, WALL_VALUE
from maze_validator import MazeValidator


def _json_default(obj):
    """Convert numpy types into JSON-serialisable Python values."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"object of type {type(obj).__name__} is not JSON serializable")


class DataManager:
    """Saves and loads ``.npy`` maze files with sibling ``.json`` metadata."""

    def __init__(self):
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to ``save_path`` (.npy) plus a metadata .json file.

        Args:
            maze_matrix: maze matrix with values 0/1.
            save_path: destination path; ``.npy`` is appended if missing.
            metadata: optional dict stored alongside the maze.

        Returns:
            dict with ``success``, ``path``, ``metadata_path`` and ``error``.
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            arr, errors = self.validator.check_inputs(maze_matrix)
            if errors:
                raise ValueError("cannot save invalid maze: " + "; ".join(errors))
            if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
                raise ValueError("save path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")

            path = os.fspath(save_path)
            if not path.lower().endswith(MAZE_FILE_EXTENSION):
                path += MAZE_FILE_EXTENSION
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            maze = np.asarray(arr, dtype=np.uint8)
            np.save(path, maze)

            meta_path = os.path.splitext(path)[0] + METADATA_FILE_EXTENSION
            info = {
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "dtype": "uint8",
                "wall_count": int(np.count_nonzero(maze == WALL_VALUE)),
                "open_count": int(np.count_nonzero(maze == OPEN_VALUE)),
                "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(info, handle, indent=2, default=_json_default)

            result.update(success=True, path=path, metadata_path=meta_path)
        except Exception as exc:
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load and validate a ``.npy`` maze file.

        Returns:
            dict with ``success``, ``maze_matrix`` (ndarray or None),
            ``metadata`` (dict, auto-parsed from the sibling .json if present),
            ``path`` and ``error`` (None or a descriptive message).
        """
        result = {"success": False, "maze_matrix": None, "metadata": {}, "path": None, "error": None}
        try:
            if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
                raise ValueError("load path must be a non-empty string")
            path = os.fspath(load_path)
            if not path.lower().endswith(MAZE_FILE_EXTENSION):
                raise ValueError(f"unsupported file format for {path!r}; expected a .npy file")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path!r}")
            try:
                data = np.load(path, allow_pickle=False)
            except Exception as exc:
                raise ValueError(f"file is not a valid .npy file or is corrupted: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array")

            arr, errors = self.validator.check_inputs(data)
            if errors:
                raise ValueError("loaded maze failed format validation: " + "; ".join(errors))

            metadata = {
                "shape": [int(arr.shape[0]), int(arr.shape[1])],
                "wall_count": int(np.count_nonzero(arr == WALL_VALUE)),
                "open_count": int(np.count_nonzero(arr == OPEN_VALUE)),
            }
            metadata.update(self._read_metadata(path))
            result.update(success=True, maze_matrix=arr, metadata=metadata, path=path)
        except Exception as exc:
            result["error"] = str(exc)
        return result

    @staticmethod
    def _read_metadata(path):
        """Read the sibling metadata JSON of a maze file; returns {} if unavailable."""
        meta_path = os.path.splitext(path)[0] + METADATA_FILE_EXTENSION
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}
