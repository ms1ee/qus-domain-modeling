"""Saving and loading of maze data in .npy format with JSON metadata sidecars."""

import json
import os

import numpy as np

from config import Config
from maze_utils import to_maze_array


class DataManager:
    """Persists maze matrices as .npy files with optional JSON metadata."""

    SUPPORTED_FORMATS = ("npy",)

    def __init__(self, base_directory=None, file_format="npy", config=None):
        self.config = config if config is not None else Config()
        if base_directory is None:
            base_directory = self.config.get("base_directory", "data")
        self.base_directory = str(base_directory)
        self.file_format = file_format

    def default_path(self, name):
        """Return a path for name inside base_directory."""
        return os.path.join(self.base_directory, name)

    @staticmethod
    def _check_path(path, must_exist=False):
        if not isinstance(path, (str, os.PathLike)):
            raise TypeError("path must be a string or path-like object")
        text = os.fspath(path)
        if not text.strip():
            raise ValueError("path must not be empty")
        if not text.lower().endswith(".npy"):
            text = text + ".npy"
        if must_exist and not os.path.exists(text):
            raise FileNotFoundError(f"file not found: {text}")
        return text

    @staticmethod
    def _metadata_path(npy_path):
        return os.path.splitext(npy_path)[0] + ".json"

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Returns a dict with keys success, path, metadata_path and error.
        """
        try:
            if self.file_format not in self.SUPPORTED_FORMATS:
                raise ValueError(f"unsupported file format '{self.file_format}'")
            arr = to_maze_array(maze_matrix)
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dictionary or None")
            path = self._check_path(save_path)
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr, allow_pickle=False)
            meta_path = self._metadata_path(path)
            document = {
                "rows": int(arr.shape[0]),
                "columns": int(arr.shape[1]),
                "dtype": str(arr.dtype),
                "metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(document, handle, indent=2, default=str)
        except (TypeError, ValueError, OSError) as exc:
            return {"success": False, "path": None, "metadata_path": None,
                    "error": f"failed to save maze: {exc}"}
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata.

        Returns a dict with keys success, maze_matrix, metadata and error.
        """
        try:
            path = self._check_path(load_path, must_exist=True)
            raw = np.load(path, allow_pickle=False)
            arr = to_maze_array(raw)
            metadata = {}
            meta_path = self._metadata_path(path)
            if os.path.exists(meta_path):
                with open(meta_path, "r", encoding="utf-8") as handle:
                    document = json.load(handle)
                if isinstance(document, dict):
                    metadata = document.get("metadata", document)
        except (TypeError, ValueError, OSError) as exc:
            return {"success": False, "maze_matrix": None, "metadata": {},
                    "error": f"failed to load maze: {exc}"}
        return {"success": True, "maze_matrix": arr, "metadata": metadata, "error": None}
