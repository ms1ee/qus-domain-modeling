"""Saving and loading maze matrices (.json and .npy)."""

from __future__ import annotations

import json
import os

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices. Metadata (e.g. generation time) is not stored."""

    def __init__(self, save_path: str = "") -> None:
        self.save_path = save_path
        self.file_size = 0
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path=None) -> dict:
        """Save to .json (matrix plus shape) or .npy (numpy binary).

        Returns {"saved", "save_path", "file_size", "error"}.
        """
        path = str(save_path if save_path is not None else self.save_path)
        if not path:
            return self._save_fail("no save path given")
        extension = os.path.splitext(path)[1].lower()
        if extension not in (".json", ".npy"):
            return self._save_fail("save path must end with .json or .npy")
        report = self._validator.validate(maze_matrix)
        if not report["valid"]:
            return self._save_fail("cannot save invalid maze: " + "; ".join(report["error_messages"]))

        matrix = np.asarray(maze_matrix)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if extension == ".json":
                payload = {"shape": list(matrix.shape), "maze_matrix": matrix.astype(int).tolist()}
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
            else:
                with open(path, "wb") as handle:
                    np.save(handle, matrix)
            size = os.path.getsize(path)
        except OSError as exc:
            return self._save_fail(f"cannot write file {path}: {exc}")

        self.file_size = size
        self.save_path = path
        return {"saved": True, "save_path": path, "file_size": size, "error": None}

    def load_maze(self, load_path) -> dict:
        """Load a .npy maze and validate its format.

        Returns {"loaded", "maze_matrix", "load_path", "error"}. Metadata is not loaded.
        """
        path = str(load_path)
        if os.path.splitext(path)[1].lower() != ".npy":
            return self._load_fail(path, "only .npy files can be loaded")
        if not os.path.isfile(path):
            return self._load_fail(path, "file not found")
        try:
            matrix = np.load(path, allow_pickle=False)
        except Exception as exc:
            return self._load_fail(path, f"invalid or corrupted .npy file: {exc}")
        if not isinstance(matrix, np.ndarray):
            return self._load_fail(path, "file does not contain a numpy array")
        report = self._validator.validate(matrix)
        if not report["valid"]:
            return self._load_fail(path, "loaded matrix failed validation: " + "; ".join(report["error_messages"]))
        self.file_size = os.path.getsize(path)
        return {"loaded": True, "maze_matrix": matrix, "load_path": path, "error": None}

    @staticmethod
    def _save_fail(message: str) -> dict:
        return {"saved": False, "save_path": None, "file_size": 0, "error": message}

    @staticmethod
    def _load_fail(path: str, message: str) -> dict:
        return {"loaded": False, "maze_matrix": None, "load_path": path, "error": message}
