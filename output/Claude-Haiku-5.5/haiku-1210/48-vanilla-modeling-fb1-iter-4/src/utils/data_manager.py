"""Saving and loading mazes in numpy (.npy) format with JSON metadata sidecars.

Metadata is stored next to the matrix as `<name>.meta.json`.
"""

import json
import os
from datetime import datetime

import numpy as np


def _json_default(value):
    """Convert numpy and other non-JSON types into serialisable values."""
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, tuple):
        return list(value)
    return str(value)


def _meta_path_for(npy_path):
    return npy_path[:-len(".npy")] + ".meta.json"


class DataManager:
    """Persists maze matrices and metadata to disk."""

    SUFFIX = ".npy"

    def __init__(self, default_save_path="data/mazes"):
        self.default_save_path = default_save_path

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix and metadata.

        Returns dict: save_status (bool), file_path, file_size (bytes),
        metadata_path, error.
        """
        if not isinstance(maze_matrix, np.ndarray):
            return self._save_fail("maze_matrix must be a numpy.ndarray")
        if maze_matrix.size == 0 or maze_matrix.ndim != 2:
            return self._save_fail("maze_matrix must be a non-empty 2D matrix")
        if not (np.issubdtype(maze_matrix.dtype, np.integer) or maze_matrix.dtype == np.bool_):
            return self._save_fail(f"maze_matrix has incorrect data type {maze_matrix.dtype}")
        if not np.isin(maze_matrix, (0, 1)).all():
            return self._save_fail("maze_matrix contains values other than 0 and 1")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_fail("metadata must be a dict or None")

        if save_path is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.default_save_path, f"maze_{stamp}{self.SUFFIX}")
        else:
            path = str(save_path)
        if not path.endswith(self.SUFFIX):
            path += self.SUFFIX

        meta = dict(metadata) if metadata else {}
        meta.setdefault("size", list(maze_matrix.shape))
        meta.setdefault("dtype", "uint8")
        meta.setdefault("file_format", "npy")
        meta.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze_matrix.astype(np.uint8))
            meta_path = _meta_path_for(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
            file_size = os.path.getsize(path)
        except OSError as exc:
            return self._save_fail(f"failed to save maze: {exc}")

        return {
            "save_status": True,
            "file_path": path,
            "file_size": int(file_size),
            "metadata_path": meta_path,
            "error": None,
        }

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata.

        Returns dict: maze_matrix (ndarray or None), metadata (dict),
        load_status (bool), error.
        """
        path = str(load_path)
        if not os.path.isfile(path):
            return self._load_fail(f"file not found: {path}")
        if not path.endswith(self.SUFFIX):
            return self._load_fail(f"unsupported file format for {path}; expected .npy")
        try:
            array = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_fail(f"file is not a valid numpy .npy file: {exc}")

        if not isinstance(array, np.ndarray):
            return self._load_fail("file does not contain a numpy array")
        if array.size == 0 or array.ndim != 2:
            return self._load_fail(f"loaded matrix must be non-empty 2D, got shape {array.shape}")
        if not (np.issubdtype(array.dtype, np.integer) or array.dtype == np.bool_):
            return self._load_fail(f"loaded matrix has incorrect data type {array.dtype}")
        if not np.isin(array, (0, 1)).all():
            return self._load_fail("loaded matrix is corrupted: values other than 0 and 1 found")

        metadata = {
            "size": list(array.shape),
            "dtype": str(array.dtype),
            "file_format": "npy",
            "file_size": int(os.path.getsize(path)),
        }
        meta_path = _meta_path_for(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    metadata.update(stored)
            except (OSError, json.JSONDecodeError):
                metadata["metadata_warning"] = "metadata sidecar could not be parsed"

        return {
            "maze_matrix": array.astype(np.uint8),
            "metadata": metadata,
            "load_status": True,
            "error": None,
        }

    @staticmethod
    def _save_fail(message):
        return {
            "save_status": False,
            "file_path": None,
            "file_size": 0,
            "metadata_path": None,
            "error": message,
        }

    @staticmethod
    def _load_fail(message):
        return {
            "maze_matrix": None,
            "metadata": {},
            "load_status": False,
            "error": message,
        }
