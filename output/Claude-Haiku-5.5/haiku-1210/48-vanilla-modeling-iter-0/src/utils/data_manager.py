"""Maze file saving and loading in numpy (.npy) format with JSON metadata."""

import datetime
import json
import os

import numpy as np

from algorithms.common import ensure_maze_matrix
from config import DEFAULT_SAVE_PATH

METADATA_SUFFIX = ".meta.json"


class DataManager:
    """Saves and loads maze matrices.

    Maze matrices are stored as .npy files. Metadata is stored in a sidecar
    JSON file (<name>.meta.json) next to the .npy file, so that .npy files
    can be loaded without pickle.
    """

    def __init__(self, default_save_path=None):
        self.default_save_path = default_save_path or DEFAULT_SAVE_PATH

    def save(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix.

        Returns:
            dict with keys: saved, error_message, file_path, file_size,
            metadata_path, metadata.
        """
        try:
            matrix = ensure_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._save_failure(str(exc))
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dictionary or None")

        path = str(save_path) if save_path is not None else os.path.join(
            self.default_save_path, "maze.npy")
        if os.path.splitext(path)[1].lower() != ".npy":
            return self._save_failure("save path must have the .npy extension")

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, matrix, allow_pickle=False)

            meta = {
                "rows": int(matrix.shape[0]),
                "columns": int(matrix.shape[1]),
                "dtype": "uint8",
                "format": "npy",
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            meta.update(metadata or {})
            meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
            file_size = os.path.getsize(path)
        except OSError as exc:
            return self._save_failure(f"could not write file: {exc}")

        return {
            "saved": True,
            "error_message": None,
            "file_path": os.path.abspath(path),
            "file_size": int(file_size),
            "metadata_path": os.path.abspath(meta_path),
            "metadata": meta,
        }

    def load(self, load_path):
        """Load a maze matrix from a .npy file.

        Returns:
            dict with keys: loaded, error_message, maze_matrix, metadata,
            file_size, warnings.
        """
        if load_path is None:
            return self._load_failure("load_path must not be None")
        path = str(load_path)
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        if os.path.splitext(path)[1].lower() != ".npy":
            return self._load_failure("file must have the .npy extension")

        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_failure(f"file is not a valid or readable .npy file: {exc}")

        if not isinstance(data, np.ndarray):
            return self._load_failure("npy file does not contain an array")
        try:
            matrix = ensure_maze_matrix(data)
        except (TypeError, ValueError) as exc:
            return self._load_failure(f"integrity check failed: {exc}")

        warnings = []
        if data.dtype != np.uint8:
            warnings.append(f"data converted from {data.dtype} to uint8")

        stored = {}
        meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded_meta = json.load(handle)
                if isinstance(loaded_meta, dict):
                    stored = loaded_meta
                else:
                    warnings.append("metadata file does not contain a JSON object; ignored")
            except (OSError, json.JSONDecodeError):
                warnings.append("metadata file could not be parsed; ignored")

        parsed = {
            "rows": int(matrix.shape[0]),
            "columns": int(matrix.shape[1]),
            "dtype": "uint8",
            "format": "npy",
        }
        metadata = {**stored, **parsed}

        return {
            "loaded": True,
            "error_message": None,
            "maze_matrix": matrix,
            "metadata": metadata,
            "file_size": int(os.path.getsize(path)),
            "warnings": warnings,
        }

    @staticmethod
    def _save_failure(message):
        return {
            "saved": False,
            "error_message": message,
            "file_path": None,
            "file_size": 0,
            "metadata_path": None,
            "metadata": None,
        }

    @staticmethod
    def _load_failure(message):
        return {
            "loaded": False,
            "error_message": message,
            "maze_matrix": None,
            "metadata": None,
            "file_size": 0,
            "warnings": [],
        }
