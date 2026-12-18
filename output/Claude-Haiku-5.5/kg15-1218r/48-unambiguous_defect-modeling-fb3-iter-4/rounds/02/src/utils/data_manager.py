"""Maze persistence using .npy binary files with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from config import Config
from maze_validator import check_structure

SUPPORTED_FORMATS = ("npy",)


def _jsonable(value):
    """Recursively convert a value into JSON-serialisable Python objects."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return _jsonable(value.tolist())
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _metadata_path(maze_path):
    return os.path.splitext(maze_path)[0] + ".json"


class DataManager:
    """Saves and loads maze matrices with validation and metadata."""

    def __init__(self, save_path=None, load_path=None, file_format=None, config=None):
        self.config = config if config is not None else Config()
        self.file_format = str(file_format or self.config.get("file_format", "npy")).lower()
        if self.file_format not in SUPPORTED_FORMATS:
            raise ValueError(
                f"unsupported file format '{self.file_format}'; "
                f"supported: {', '.join(SUPPORTED_FORMATS)}"
            )
        self.save_path = save_path
        self.load_path = load_path

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze as .npy with a JSON metadata file next to it.

        Returns a dict with keys success, error, path, metadata_path.
        """
        path = save_path or self.save_path
        if not path:
            return self._save_failure("no save path specified")
        arr, errors = check_structure(maze_matrix)
        if errors:
            return self._save_failure("; ".join(errors))
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dict or None")

        path = str(path)
        if not path.lower().endswith(".npy"):
            path += ".npy"
        meta_path = _metadata_path(path)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr, allow_pickle=False)
            info = {
                "shape": list(arr.shape),
                "dtype": "uint8",
                "format": "npy",
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            info.update(metadata or {})
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(_jsonable(info), handle, indent=2)
        except (OSError, ValueError, TypeError) as exc:
            return self._save_failure(f"failed to save maze: {exc}")
        return {"success": True, "error": None, "path": path, "metadata_path": meta_path}

    def load_maze(self, load_path=None):
        """Load a maze saved with save_maze.

        Returns a dict with keys success, error, maze_matrix, metadata, path.
        Structural format checks are applied; connectivity is left to
        MazeValidator so that disconnected mazes can still be inspected.
        """
        path = load_path or self.load_path
        if not path:
            return self._load_failure("no load path specified")
        path = str(path)
        if not path.lower().endswith(".npy"):
            return self._load_failure("unsupported file format; expected a .npy file")
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        try:
            raw = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return self._load_failure(f"failed to read file: {exc}")

        arr, errors = check_structure(raw)
        if errors:
            return self._load_failure("; ".join(errors))

        metadata = {}
        meta_path = _metadata_path(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                return self._load_failure(f"failed to read metadata: {exc}")
            if isinstance(loaded, dict):
                metadata = loaded
        return {
            "success": True,
            "error": None,
            "maze_matrix": arr,
            "metadata": metadata,
            "path": path,
        }

    @staticmethod
    def _save_failure(message):
        return {"success": False, "error": message, "path": None, "metadata_path": None}

    @staticmethod
    def _load_failure(message):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "metadata": {},
            "path": None,
        }
