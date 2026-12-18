"""Maze persistence: JSON and NumPy (.npy) save/load with validation."""

import json
import os

import numpy as np

from config import JSON_EXTENSION, NPY_EXTENSION


class DataManager:
    """Save and load maze matrices."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as JSON (only the matrix is stored, no metadata).

        Returns a dict: success, file_path, file_size_bytes, message.
        """
        result = {"success": False, "file_path": None, "file_size_bytes": 0, "message": ""}
        try:
            self._check_matrix(maze_matrix)
            path = self._with_extension(save_path, JSON_EXTENSION)
            self._ensure_directory(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"maze_matrix": np.asarray(maze_matrix).tolist()}, handle)
            size = os.path.getsize(path)
            result.update(
                success=True,
                file_path=os.path.abspath(path),
                file_size_bytes=size,
                message=f"Maze saved to {path} ({size} bytes).",
            )
        except (TypeError, ValueError, OSError) as exc:
            result["message"] = f"Save failed: {exc}"
        return result

    def save_npy(self, maze_matrix, save_path):
        """Save a maze matrix in NumPy binary format (.npy)."""
        result = {"success": False, "file_path": None, "file_size_bytes": 0, "message": ""}
        try:
            self._check_matrix(maze_matrix)
            path = self._with_extension(save_path, NPY_EXTENSION)
            self._ensure_directory(path)
            with open(path, "wb") as handle:
                np.save(handle, np.asarray(maze_matrix), allow_pickle=False)
            size = os.path.getsize(path)
            result.update(
                success=True,
                file_path=os.path.abspath(path),
                file_size_bytes=size,
                message=f"Maze saved to {path} ({size} bytes).",
            )
        except (TypeError, ValueError, OSError) as exc:
            result["message"] = f"Save failed: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze from .npy (or .json) with integrity checks.

        Returns a dict: success, maze_matrix, message. Metadata is not loaded.
        """
        result = {"success": False, "maze_matrix": None, "message": ""}
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                raise TypeError(f"load_path must be a string path, got {type(load_path).__name__}")
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            ext = os.path.splitext(path)[1].lower()
            if ext == NPY_EXTENSION:
                matrix = self._load_npy(path)
            elif ext == JSON_EXTENSION:
                matrix = self._load_json(path)
            else:
                raise ValueError(f"unsupported file format '{ext}'; use .npy or .json")
            self._check_matrix(matrix)
            result.update(success=True, maze_matrix=matrix, message=f"Loaded maze from {path}.")
        except (TypeError, ValueError, OSError, EOFError) as exc:
            result["message"] = f"Load failed: {exc}"
        return result

    @staticmethod
    def _load_npy(path):
        try:
            data = np.load(path, allow_pickle=False)
        except (ValueError, EOFError, OSError) as exc:
            raise ValueError(f"corrupted or unreadable .npy file: {exc}") from exc
        if not isinstance(data, np.ndarray):
            raise ValueError("file does not contain a single numpy array")
        return data

    @staticmethod
    def _load_json(path):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict) or "maze_matrix" not in payload:
            raise ValueError("JSON file does not contain a 'maze_matrix' entry")
        try:
            return np.array(payload["maze_matrix"])
        except (ValueError, TypeError) as exc:
            raise ValueError(f"invalid maze_matrix content: {exc}") from exc

    @staticmethod
    def _check_matrix(matrix):
        if not isinstance(matrix, np.ndarray):
            raise TypeError(f"maze matrix must be numpy.ndarray, got {type(matrix).__name__}")
        if matrix.ndim != 2:
            raise ValueError(f"maze matrix must be 2-D, got {matrix.ndim}-D")
        if matrix.size == 0:
            raise ValueError("maze matrix is empty")
        if not np.issubdtype(matrix.dtype, np.number):
            raise TypeError(f"maze matrix must be numeric, got dtype {matrix.dtype}")

    @staticmethod
    def _with_extension(path, extension):
        if not isinstance(path, (str, os.PathLike)):
            raise TypeError(f"save_path must be a string path, got {type(path).__name__}")
        text = os.fspath(path)
        if not text:
            raise ValueError("save_path must not be empty")
        root, current = os.path.splitext(text)
        if current == "":
            return text + extension
        if current.lower() != extension:
            raise ValueError(f"unsupported extension '{current}'; expected '{extension}'")
        return text

    @staticmethod
    def _ensure_directory(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
