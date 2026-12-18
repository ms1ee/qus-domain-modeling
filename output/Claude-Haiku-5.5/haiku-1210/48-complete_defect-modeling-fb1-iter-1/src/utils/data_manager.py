"""Saving and loading maze matrices (.npy) with JSON metadata sidecars."""

import json
import os
from datetime import datetime

import numpy as np

from config import Config
from maze_validator import MazeValidator

METADATA_SUFFIX = ".meta.json"
SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)


def _json_default(value):
    """Convert numpy scalars and other objects into JSON-serializable values."""
    if hasattr(value, "item"):
        return value.item()
    return str(value)


def resolve_input_path(path):
    """Return an existing path for path.

    Relative paths are tried first as given (current directory), then relative
    to the project root (parent of src/). If neither exists, the original path
    is returned so the caller can report a clear error.
    """
    if os.path.isabs(path) or os.path.isfile(path):
        return path
    candidate = os.path.join(PROJECT_ROOT, path)
    if os.path.isfile(candidate):
        return candidate
    return path


class DataManager:
    """Saves and loads mazes as .npy files with optional metadata.

    Metadata is stored next to the matrix in a file named
    "<name>.meta.json".

    Attributes:
        config: Config instance providing settings.
        save_path: path of the last successful save.
        load_path: path of the last successful load.
    """

    def __init__(self, config=None):
        self.config = config or Config()
        self.save_path = None
        self.load_path = None
        self._validator = MazeValidator()

    @staticmethod
    def metadata_path_for(npy_path):
        """Return the metadata sidecar path for a .npy file path."""
        return os.path.splitext(npy_path)[0] + METADATA_SUFFIX

    def save(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: numpy.ndarray maze (0/1 values).
            save_path: destination path; ".npy" is appended if missing.
            metadata: optional dict stored alongside the matrix.

        Returns:
            dict with success (bool), path, metadata_path and error.
        """

        def failure(message):
            return {"success": False, "path": None, "metadata_path": None, "error": message}

        errors = self._validator.validate_matrix(maze_matrix)
        if errors:
            return failure("; ".join(errors))
        if not isinstance(save_path, str) or not save_path.strip():
            return failure("save_path must be a non-empty string")
        if metadata is not None and not isinstance(metadata, dict):
            return failure("metadata must be a dict or None")

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        meta = dict(metadata) if metadata else {}
        meta.setdefault("size", list(maze_matrix.shape))
        meta.setdefault("algorithm", "unknown")
        meta.setdefault("generation_time", None)
        meta.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))

        meta_path = self.metadata_path_for(path)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze_matrix.astype(np.uint8))
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
        except OSError as exc:
            return failure(f"failed to write file: {exc}")

        self.save_path = path
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load(self, load_path):
        """Load a maze matrix from a .npy file and parse its metadata.

        Relative paths that do not exist in the current directory are also
        looked up relative to the project root.

        Returns:
            dict with success (bool), maze_matrix (ndarray or None), metadata
            (dict or None) and error (str or None).
        """

        def failure(message):
            return {"success": False, "maze_matrix": None, "metadata": None, "error": message}

        if not isinstance(load_path, str) or not load_path.strip():
            return failure("load_path must be a non-empty string")
        load_path = resolve_input_path(load_path)
        if not os.path.isfile(load_path):
            return failure(f"file not found: {load_path}")
        if not load_path.lower().endswith(".npy"):
            return failure("unsupported file format; expected a .npy file")
        try:
            data = np.load(load_path, allow_pickle=False)
        except Exception as exc:  # corrupt or unreadable numpy file
            return failure(f"failed to read .npy file (invalid or corrupt): {exc}")

        errors = self._validator.validate_matrix(data)
        if errors:
            return failure("; ".join(errors))

        meta_path = self.metadata_path_for(load_path)
        metadata = None
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    parsed = json.load(handle)
                if isinstance(parsed, dict):
                    metadata = parsed
            except (OSError, ValueError):
                metadata = None
        if metadata is None:
            modified = datetime.fromtimestamp(os.path.getmtime(load_path))
            metadata = {
                "size": list(data.shape),
                "algorithm": "unknown",
                "generation_time": None,
                "created_at": modified.isoformat(timespec="seconds"),
            }

        self.load_path = load_path
        return {"success": True, "maze_matrix": data, "metadata": metadata, "error": None}
