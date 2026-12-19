"""Saving and loading maze matrices in .json and .npy formats."""

import json
import os

import numpy as np


class DataManager:
    """Persist maze matrices to disk and load them back with validation."""

    def __init__(self, base_directory="."):
        self.base_directory = str(base_directory)

    def _resolve(self, path):
        """Resolve a path relative to base_directory unless it is absolute."""
        if os.path.isabs(path):
            return path
        return os.path.join(self.base_directory, path)

    @staticmethod
    def _check_matrix(maze_matrix):
        """Ensure the value is a non-empty 2D numeric numpy array."""
        if isinstance(maze_matrix, (list, tuple)):
            try:
                maze_matrix = np.asarray(maze_matrix)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"maze matrix could not be converted: {exc}") from exc
        if not isinstance(maze_matrix, np.ndarray):
            raise TypeError(f"maze matrix must be numpy.ndarray, got {type(maze_matrix).__name__}")
        if maze_matrix.size == 0:
            raise ValueError("maze matrix is empty")
        if maze_matrix.ndim != 2:
            raise ValueError(f"maze matrix must be 2-dimensional, got shape {maze_matrix.shape}")
        if not (np.issubdtype(maze_matrix.dtype, np.number) or maze_matrix.dtype == np.bool_):
            raise ValueError(f"maze matrix must be numeric, got dtype {maze_matrix.dtype}")
        return maze_matrix

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as .json or .npy.

        Returns:
            dict with saved (bool), file_path, file_size (bytes) and error.
        """
        result = {"saved": False, "file_path": None, "file_size": 0, "error": None}
        try:
            if not isinstance(save_path, str) or not save_path:
                raise ValueError("save_path must be a non-empty string")
            arr = self._check_matrix(maze_matrix)
            path = self._resolve(save_path)
            extension = os.path.splitext(path)[1].lower()
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            if extension == ".npy":
                with open(path, "wb") as handle:
                    np.save(handle, arr, allow_pickle=False)
            elif extension == ".json":
                payload = {
                    "shape": list(arr.shape),
                    "dtype": str(arr.dtype),
                    "maze_matrix": arr.tolist(),
                }
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
            else:
                raise ValueError(f"unsupported save format '{extension}'; use .json or .npy")
            result.update(saved=True, file_path=path, file_size=os.path.getsize(path))
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"Failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze matrix from .npy (or .json) with format validation.

        Returns:
            dict with maze_matrix (numpy.ndarray or None), loaded (bool),
            file_path and error.
        """
        result = {"maze_matrix": None, "loaded": False, "file_path": None, "error": None}
        try:
            if not isinstance(load_path, str) or not load_path:
                raise ValueError("load_path must be a non-empty string")
            path = self._resolve(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            extension = os.path.splitext(path)[1].lower()
            if extension == ".npy":
                try:
                    with open(path, "rb") as handle:
                        arr = np.load(handle, allow_pickle=False)
                except (ValueError, EOFError) as exc:
                    raise ValueError(f"corrupted or invalid .npy file: {exc}") from exc
            elif extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    raise ValueError("invalid JSON maze file: missing 'maze_matrix' key")
                arr = np.array(payload["maze_matrix"], dtype=payload.get("dtype", "uint8"))
            else:
                raise ValueError(f"unsupported load format '{extension}'; use .npy or .json")
            arr = self._check_matrix(arr)
            result.update(maze_matrix=arr, loaded=True, file_path=path)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"Failed to load maze: {exc}"
        return result
