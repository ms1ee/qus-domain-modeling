"""Maze persistence: JSON saving and NumPy (.npy) loading with validation."""

from __future__ import annotations

import json
import os

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Saves and loads maze matrices."""

    JSON_EXTENSION = ".json"
    NPY_EXTENSION = ".npy"

    def __init__(self, save_path=None, load_path=None) -> None:
        self.save_path = save_path
        self.load_path = load_path
        self.file_size = 0

    @staticmethod
    def _failure(message: str) -> dict:
        return {"success": False, "error": message, "file_size": 0}

    def save_maze(self, maze_matrix, save_path) -> dict:
        """Save a maze matrix as JSON (matrix only; metadata is not stored).

        Returns {"success", "save_path", "file_size", "error"}.
        """
        if not isinstance(save_path, str) or not save_path:
            return self._failure("save_path must be a non-empty string")
        if os.path.splitext(save_path)[1].lower() != self.JSON_EXTENSION:
            return self._failure("save_path must end with .json")
        report = MazeValidator().validate(maze_matrix)
        if not report["valid"]:
            return self._failure("; ".join(report["error_messages"]))
        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump({"maze_matrix": maze_matrix.tolist()}, handle)
            self.file_size = os.path.getsize(save_path)
        except OSError as exc:
            return self._failure(f"could not write file: {exc}")
        self.save_path = save_path
        return {"success": True, "save_path": save_path, "file_size": self.file_size, "error": None}

    def save_npy(self, maze_matrix, save_path) -> dict:
        """Save a maze matrix in NumPy binary (.npy) format."""
        if not isinstance(save_path, str) or not save_path:
            return self._failure("save_path must be a non-empty string")
        if os.path.splitext(save_path)[1].lower() != self.NPY_EXTENSION:
            return self._failure("save_path must end with .npy")
        report = MazeValidator().validate(maze_matrix)
        if not report["valid"]:
            return self._failure("; ".join(report["error_messages"]))
        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            np.save(save_path, maze_matrix, allow_pickle=False)
            self.file_size = os.path.getsize(save_path)
        except OSError as exc:
            return self._failure(f"could not write file: {exc}")
        self.save_path = save_path
        return {"success": True, "save_path": save_path, "file_size": self.file_size, "error": None}

    def load_maze(self, load_path) -> dict:
        """Load a maze from a .npy file and validate its format and integrity.

        Returns {"success", "maze_matrix", "file_size", "error"}; metadata is not loaded.
        """
        if not isinstance(load_path, str) or not load_path:
            return self._failure("load_path must be a non-empty string")
        if os.path.splitext(load_path)[1].lower() != self.NPY_EXTENSION:
            return self._failure("load_path must end with .npy")
        if not os.path.isfile(load_path):
            return self._failure(f"file not found: {load_path}")
        try:
            data = np.load(load_path, allow_pickle=False)
        except Exception as exc:  # corrupted or unreadable file
            return self._failure(f"invalid or corrupted .npy file: {exc}")
        if not isinstance(data, np.ndarray):
            return self._failure("file does not contain a single numpy array")
        report = MazeValidator().validate(data)
        if not report["valid"]:
            return self._failure("; ".join(report["error_messages"]))
        self.load_path = load_path
        self.file_size = os.path.getsize(load_path)
        return {"success": True, "maze_matrix": data, "file_size": self.file_size, "error": None}

    def load_json(self, load_path) -> dict:
        """Load a maze previously saved with save_maze."""
        if not isinstance(load_path, str) or not load_path:
            return self._failure("load_path must be a non-empty string")
        if os.path.splitext(load_path)[1].lower() != self.JSON_EXTENSION:
            return self._failure("load_path must end with .json")
        if not os.path.isfile(load_path):
            return self._failure(f"file not found: {load_path}")
        try:
            with open(load_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            data = np.array(payload["maze_matrix"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return self._failure(f"invalid or corrupted JSON maze file: {exc}")
        report = MazeValidator().validate(data)
        if not report["valid"]:
            return self._failure("; ".join(report["error_messages"]))
        self.load_path = load_path
        self.file_size = os.path.getsize(load_path)
        return {"success": True, "maze_matrix": data, "file_size": self.file_size, "error": None}
