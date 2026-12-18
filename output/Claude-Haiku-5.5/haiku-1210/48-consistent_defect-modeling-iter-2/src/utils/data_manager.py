"""Saving and loading of maze matrices (JSON and NumPy .npy formats)."""
import json
import os

import numpy as np


class DataManager:
    """Manages persisted maze files relative to a base directory.

    Attributes:
        base_directory: directory used to resolve relative paths.
    """

    def __init__(self, base_directory="."):
        self.base_directory = os.path.abspath(base_directory)

    def _resolve(self, path):
        if not isinstance(path, (str, os.PathLike)) or not os.fspath(path).strip():
            raise ValueError("path must be a non-empty string")
        text = os.fspath(path)
        return text if os.path.isabs(text) else os.path.join(self.base_directory, text)

    @staticmethod
    def _matrix_from_input(maze_matrix):
        if maze_matrix is None:
            raise ValueError("maze matrix must not be None")
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise TypeError("maze matrix must be a rectangular numeric array") from exc
        if arr.size == 0:
            raise ValueError("maze matrix is empty")
        if arr.ndim != 2:
            raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
        if not np.issubdtype(arr.dtype, np.integer):
            raise TypeError(f"maze matrix must contain integer values, got dtype {arr.dtype}")
        return arr

    @staticmethod
    def _failure(message):
        return {"success": False, "file_path": None, "file_size": 0, "error": message}

    def save_maze(self, maze_matrix, save_path):
        """Save the maze matrix as JSON (.json). Metadata is not saved.

        Returns:
            dict with success, file_path, file_size and error.
        """
        try:
            arr = self._matrix_from_input(maze_matrix)
            full_path = self._resolve(save_path)
            if os.path.splitext(full_path)[1].lower() != ".json":
                raise ValueError("save_path must end with .json")
            directory = os.path.dirname(full_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": arr.tolist()}
            with open(full_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            return {
                "success": True,
                "file_path": full_path,
                "file_size": os.path.getsize(full_path),
                "error": None,
            }
        except (OSError, ValueError, TypeError) as exc:
            return self._failure(str(exc))

    def save_maze_npy(self, maze_matrix, save_path):
        """Save the maze matrix in numpy binary format (.npy)."""
        try:
            arr = self._matrix_from_input(maze_matrix)
            full_path = self._resolve(save_path)
            if os.path.splitext(full_path)[1].lower() != ".npy":
                raise ValueError("save_path must end with .npy")
            directory = os.path.dirname(full_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            np.save(full_path, arr, allow_pickle=False)
            return {
                "success": True,
                "file_path": full_path,
                "file_size": os.path.getsize(full_path),
                "error": None,
            }
        except (OSError, ValueError, TypeError) as exc:
            return self._failure(str(exc))

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy or .json file.

        Validates file existence, extension, format and matrix integrity.
        Metadata is not loaded.

        Returns:
            dict with success, maze_matrix, file_size and error.
        """
        failure = {"success": False, "maze_matrix": None, "file_size": 0}
        try:
            full_path = self._resolve(load_path)
            if not os.path.isfile(full_path):
                return {**failure, "error": f"file not found: {full_path}"}
            ext = os.path.splitext(full_path)[1].lower()
            size = os.path.getsize(full_path)
            if ext == ".npy":
                arr = self._load_npy(full_path)
            elif ext == ".json":
                arr = self._load_json(full_path)
            else:
                return {**failure, "error": "unsupported file format; use .npy or .json"}
            return {"success": True, "maze_matrix": arr, "file_size": size, "error": None}
        except Exception as exc:  # any malformed file must not crash the caller
            return {**failure, "error": f"failed to load maze: {exc}"}

    @staticmethod
    def _load_npy(full_path):
        try:
            arr = np.load(full_path, allow_pickle=False)
        except Exception as exc:
            raise ValueError(f"invalid .npy file format: {exc}") from exc
        if not isinstance(arr, np.ndarray):
            raise ValueError("file does not contain a numpy array")
        return DataManager._check_integrity(arr)

    @staticmethod
    def _load_json(full_path):
        try:
            with open(full_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON format: {exc}") from exc
        if not isinstance(data, dict) or "maze_matrix" not in data:
            raise ValueError("JSON file must contain a 'maze_matrix' key")
        arr = np.asarray(data["maze_matrix"])
        return DataManager._check_integrity(arr)

    @staticmethod
    def _check_integrity(arr):
        if arr.size == 0:
            raise ValueError("loaded maze matrix is empty")
        if arr.ndim != 2:
            raise ValueError(f"loaded maze must be 2-dimensional, got shape {arr.shape}")
        if not np.issubdtype(arr.dtype, np.integer):
            raise ValueError(f"loaded maze must contain integer values, got dtype {arr.dtype}")
        return arr
