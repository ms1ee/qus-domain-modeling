"""Saving and loading of maze matrices in .json and .npy formats."""

import json
import os

import numpy as np

from maze_validator import MazeValidator

JSON_FORMAT_TAG = "maze-matrix"
JSON_FORMAT_VERSION = 1


class DataManager:
    """Persists maze matrices to disk and restores them."""

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path
        self.load_path = load_path

    def save_maze(self, maze_matrix, save_path=None):
        """Save a maze matrix to a .json or .npy file.

        Returns a dict with success, save_path, file_format, file_size and error.
        Metadata beyond the matrix itself is not saved.
        """
        path = save_path if save_path is not None else self.save_path
        if path is None:
            return self._failure("no save path was provided")
        check = MazeValidator().validate(maze_matrix)
        if not check["valid"]:
            return self._failure("; ".join(check["error_messages"]))
        ext = os.path.splitext(str(path))[1].lower()
        if ext not in (".json", ".npy"):
            return self._failure(f"unsupported save format {ext!r}; use .json or .npy")
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if ext == ".json":
                payload = {
                    "format": JSON_FORMAT_TAG,
                    "version": JSON_FORMAT_VERSION,
                    "shape": list(maze_matrix.shape),
                    "dtype": str(maze_matrix.dtype),
                    "maze_matrix": maze_matrix.tolist(),
                }
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
            else:
                np.save(path, maze_matrix, allow_pickle=False)
            size = os.path.getsize(path)
        except OSError as exc:
            return self._failure(f"failed to save maze: {exc}")
        return {
            "success": True,
            "error": None,
            "save_path": path,
            "file_format": ext[1:],
            "file_size": int(size),
        }

    def load_maze(self, load_path=None):
        """Load a maze matrix from a .npy (or .json) file.

        Returns a dict with success, maze_matrix, file_format, file_size and error.
        """
        path = load_path if load_path is not None else self.load_path
        if path is None:
            return self._failure("no load path was provided")
        if not os.path.isfile(path):
            return self._failure(f"file not found: {path}")
        ext = os.path.splitext(str(path))[1].lower()
        try:
            if ext == ".npy":
                matrix = np.load(path, allow_pickle=False)
            elif ext == ".json":
                matrix = self._load_json(path)
            else:
                return self._failure(f"unsupported file format {ext!r}; use .npy")
        except (OSError, ValueError, EOFError, KeyError, TypeError) as exc:
            return self._failure(f"invalid or corrupted file {path}: {exc}")

        if not isinstance(matrix, np.ndarray):
            return self._failure("file does not contain a numpy array")
        if matrix.ndim != 2 or matrix.size == 0:
            return self._failure(
                f"loaded data must be a non-empty 2D matrix, got shape {matrix.shape}"
            )
        return {
            "success": True,
            "error": None,
            "maze_matrix": matrix,
            "file_format": ext[1:],
            "file_size": int(os.path.getsize(path)),
        }

    @staticmethod
    def _load_json(path):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict) or "maze_matrix" not in payload:
            raise KeyError("missing 'maze_matrix' key")
        dtype = np.dtype(payload.get("dtype", "int32"))
        return np.array(payload["maze_matrix"], dtype=dtype)

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "maze_matrix": None,
            "file_format": None,
            "file_size": 0,
        }
