"""Save and load mazes as .npy files with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from config import DEFAULT_SETTINGS
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices in numpy binary format with optional metadata."""

    META_SUFFIX = ".meta.json"
    KNOWN_META_KEYS = ("size", "algorithm", "created_at", "custom_data")

    def __init__(self, default_save_path=None):
        self.default_save_path = default_save_path or DEFAULT_SETTINGS["default_save_path"]

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze to a .npy file and its metadata to a sidecar JSON file.

        Returns a dict with keys: saved, file_path, file_size, metadata_path, error.
        """
        result = {
            "saved": False,
            "file_path": None,
            "file_size": 0,
            "metadata_path": None,
            "error": None,
        }
        errors = MazeValidator().check_structure(maze_matrix)
        if errors:
            result["error"] = "cannot save invalid maze: " + "; ".join(errors)
            return result
        if metadata is not None and not isinstance(metadata, dict):
            result["error"] = "metadata must be a dict or None"
            return result

        try:
            path = str(save_path or self.default_save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze_matrix.astype(np.uint8))

            meta = self._build_metadata(maze_matrix.shape, metadata or {})
            meta_path = path[:-4] + self.META_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            result.update(
                saved=True,
                file_path=os.path.abspath(path),
                file_size=os.path.getsize(path),
                metadata_path=os.path.abspath(meta_path),
            )
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a .npy maze and its metadata.

        Returns a dict with keys: loaded, maze_matrix, metadata, validation, error.
        """
        result = {
            "loaded": False,
            "maze_matrix": None,
            "metadata": None,
            "validation": None,
            "error": None,
        }
        if load_path is None:
            result["error"] = "load path must be provided"
            return result
        path = str(load_path)
        if not path.lower().endswith(".npy"):
            result["error"] = f"unsupported file format for {path!r}; expected .npy"
            return result
        if not os.path.isfile(path):
            result["error"] = f"file not found: {path}"
            return result

        try:
            array = np.load(path, allow_pickle=False)
        except Exception as exc:  # corrupted or non-numpy file
            result["error"] = f"failed to read npy file (corrupted or invalid format): {exc}"
            return result
        if not isinstance(array, np.ndarray):
            result["error"] = "file does not contain a numpy array"
            return result

        metadata = {
            "size": list(array.shape),
            "algorithm": None,
            "created_at": None,
            "custom_data": {},
        }
        meta_path = path[:-4] + self.META_SUFFIX
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    metadata.update(stored)
            except (OSError, json.JSONDecodeError) as exc:
                metadata["custom_data"] = {"metadata_error": str(exc)}

        result.update(
            loaded=True,
            maze_matrix=array,
            metadata=metadata,
            validation=MazeValidator().validate(array),
        )
        return result

    def _build_metadata(self, shape, metadata):
        custom = dict(metadata.get("custom_data", {})) if isinstance(metadata.get("custom_data", {}), dict) else {}
        for key, value in metadata.items():
            if key not in self.KNOWN_META_KEYS:
                custom[key] = value
        size = metadata.get("size")
        if size is None:
            size = list(shape)
        return {
            "size": list(size) if isinstance(size, (list, tuple)) else size,
            "algorithm": metadata.get("algorithm"),
            "created_at": metadata.get("created_at")
            or datetime.datetime.now().isoformat(timespec="seconds"),
            "custom_data": custom,
        }
