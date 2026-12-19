"""Saving and loading maze data (JSON export, NPY/JSON import)."""

import json
import os
from pathlib import Path

import numpy as np

import config
from algorithms.common import coerce_maze_matrix


class DataManager:
    """Persist maze matrices and load them back with format validation."""

    @staticmethod
    def _as_path(value):
        if isinstance(value, (str, os.PathLike)):
            return Path(value)
        raise TypeError(f"path must be a string or path-like object, got {type(value).__name__}")

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as a JSON file.

        Returns a dict with: success, file_path, file_size_bytes, error.
        """
        result = {"success": False, "file_path": None, "file_size_bytes": 0, "error": None}
        try:
            maze = coerce_maze_matrix(maze_matrix)
            path = self._as_path(save_path)
            if path.suffix.lower() != ".json":
                raise ValueError(f"save_path must end with .json, got '{path.suffix}'")
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "format": config.JSON_FORMAT_NAME,
                "version": config.JSON_FORMAT_VERSION,
                "shape": list(maze.shape),
                "dtype": str(maze.dtype),
                "maze_matrix": maze.tolist(),
            }
            with path.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            result.update(
                success=True,
                file_path=str(path.resolve()),
                file_size_bytes=os.path.getsize(path),
            )
        except Exception as exc:
            result["error"] = f"save failed: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy file (or .json written by save_maze).

        The file is checked for existence, format and integrity (2-D, non-empty,
        numeric, values 0/1). Metadata is not loaded.
        Returns a dict with: success, maze_matrix, file_path, error.
        """
        result = {"success": False, "maze_matrix": None, "file_path": None, "error": None}
        try:
            path = self._as_path(load_path)
            if not path.exists():
                raise FileNotFoundError(f"file does not exist: {path}")
            if not path.is_file():
                raise ValueError(f"path is not a file: {path}")
            suffix = path.suffix.lower()
            if suffix == ".npy":
                array = np.load(path, allow_pickle=False)
            elif suffix == ".json":
                array = self._read_json(path)
            else:
                raise ValueError(f"unsupported file format '{suffix}'; use .npy")
            if not isinstance(array, np.ndarray):
                raise ValueError("file does not contain a numpy array")
            if array.size == 0:
                raise ValueError("loaded maze matrix is empty")
            if array.ndim != 2:
                raise ValueError(f"loaded matrix must be 2-dimensional, got shape {array.shape}")
            if not np.issubdtype(array.dtype, np.integer):
                raise ValueError(f"loaded matrix has incorrect data type {array.dtype}")
            if np.any((array != 0) & (array != 1)):
                raise ValueError("loaded matrix contains values other than 0 and 1")
            result.update(success=True, maze_matrix=array, file_path=str(path.resolve()))
        except Exception as exc:
            result["error"] = f"load failed: {exc}"
        return result

    @staticmethod
    def _read_json(path):
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict) or "maze_matrix" not in payload:
            raise ValueError("JSON file does not contain a 'maze_matrix' entry")
        dtype = payload.get("dtype", "uint8")
        return np.asarray(payload["maze_matrix"], dtype=dtype)
