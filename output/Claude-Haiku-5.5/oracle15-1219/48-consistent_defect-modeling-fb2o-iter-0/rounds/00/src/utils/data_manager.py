"""Saving and loading maze matrices (.json and .npy)."""

from __future__ import annotations

import json
import os

import numpy as np

from algorithms.common import ensure_maze


class DataManager:
    """Persists maze matrices. Relative paths are resolved against base_directory.

    JSON files store only the matrix; NPY files store the numpy array.
    """

    JSON_EXT = ".json"
    NPY_EXT = ".npy"

    def __init__(self, base_directory: str = ".") -> None:
        self.base_directory = str(base_directory)

    def _resolve(self, path) -> str:
        if not isinstance(path, str) or not path.strip():
            raise ValueError("file path must be a non-empty string")
        if os.path.isabs(path):
            return path
        return os.path.join(self.base_directory, path)

    @staticmethod
    def _extension(path: str) -> str:
        return os.path.splitext(path)[1].lower()

    def save_maze(self, maze_matrix, save_path) -> dict:
        """Save a maze matrix to a .json (or .npy) file.

        Returns success, file_path, file_size (bytes), file_format and error.
        """
        try:
            arr = ensure_maze(maze_matrix)
            resolved = self._resolve(save_path)
            ext = self._extension(resolved)
            directory = os.path.dirname(os.path.abspath(resolved))
            os.makedirs(directory, exist_ok=True)
            if ext == self.JSON_EXT:
                payload = {"matrix": arr.astype(int).tolist()}
                with open(resolved, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
                fmt = "json"
            elif ext == self.NPY_EXT:
                with open(resolved, "wb") as handle:
                    np.save(handle, arr, allow_pickle=False)
                fmt = "npy"
            else:
                raise ValueError("save path must end with .json or .npy")
            return {
                "success": True,
                "file_path": resolved,
                "file_size": int(os.path.getsize(resolved)),
                "file_format": fmt,
                "error": None,
            }
        except (ValueError, OSError, TypeError) as exc:
            return {
                "success": False,
                "file_path": None,
                "file_size": 0,
                "file_format": None,
                "error": str(exc),
            }

    def load_maze(self, load_path) -> dict:
        """Load a maze matrix from a .npy (or .json) file and check its integrity.

        Returns success, maze_matrix, file_path, file_size and error.
        """
        try:
            resolved = self._resolve(load_path)
            if not os.path.isfile(resolved):
                raise FileNotFoundError(f"file not found: {resolved}")
            ext = self._extension(resolved)
            if ext == self.NPY_EXT:
                arr = np.load(resolved, allow_pickle=False)
            elif ext == self.JSON_EXT:
                with open(resolved, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, dict) or "matrix" not in data:
                    raise ValueError("JSON file does not contain a 'matrix' entry")
                arr = np.asarray(data["matrix"])
            else:
                raise ValueError("unsupported file format; use .npy or .json")
            if not isinstance(arr, np.ndarray):
                raise ValueError("file does not contain a numpy array")
            if arr.size == 0 or arr.ndim != 2:
                raise ValueError(f"loaded data has invalid shape {arr.shape}")
            if not (np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.bool_)):
                raise ValueError(f"loaded data has non-numeric dtype {arr.dtype}")
            return {
                "success": True,
                "maze_matrix": arr,
                "file_path": resolved,
                "file_size": int(os.path.getsize(resolved)),
                "error": None,
            }
        except FileNotFoundError as exc:
            return self._load_failure(str(exc))
        except (ValueError, OSError, TypeError, json.JSONDecodeError) as exc:
            return self._load_failure(f"integrity check failed: {exc}")
        except Exception as exc:  # e.g. corrupted numpy files
            return self._load_failure(f"integrity check failed: {exc}")

    @staticmethod
    def _load_failure(message: str) -> dict:
        return {
            "success": False,
            "maze_matrix": None,
            "file_path": None,
            "file_size": 0,
            "error": message,
        }
