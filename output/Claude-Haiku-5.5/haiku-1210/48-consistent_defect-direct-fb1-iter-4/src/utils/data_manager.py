"""Saving and loading of maze matrices (JSON save, NumPy .npy load)."""

import json
import os
from pathlib import Path

import numpy as np

from config import JSON_MATRIX_KEY
from maze_validator import MazeValidator


class DataManager:
    """Persist maze matrices. Metadata is not stored in saved files."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as JSON.

        Returns dict: success, path, file_size (bytes), error.
        """
        result = {"success": False, "path": None, "file_size": 0, "error": None}
        try:
            validation = MazeValidator().validate(maze_matrix)
            if not validation["valid"]:
                raise ValueError(f"invalid maze matrix: {validation['error_message']}")
            if save_path is None:
                raise ValueError("save_path must not be None")
            path = Path(save_path)
            if path.suffix.lower() != ".json":
                raise ValueError("save path must have a .json extension")
            matrix = np.asarray(maze_matrix)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({JSON_MATRIX_KEY: matrix.tolist()}, handle)
            result.update(success=True, path=str(path), file_size=os.path.getsize(path))
        except Exception as exc:  # noqa: BLE001 - report any failure to the caller
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_json(self, load_path):
        """Load a maze matrix saved by save_maze.

        Returns dict: success, maze_matrix (numpy.ndarray or None), error.
        """
        result = {"success": False, "maze_matrix": None, "error": None}
        try:
            path = Path(load_path)
            if path.suffix.lower() != ".json":
                raise ValueError("load path must have a .json extension")
            if not path.is_file():
                raise FileNotFoundError(f"file not found: {path}")
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict) or JSON_MATRIX_KEY not in payload:
                raise ValueError("JSON file does not contain a maze matrix")
            matrix = np.asarray(payload[JSON_MATRIX_KEY], dtype=np.uint8)
            validation = MazeValidator().validate(matrix)
            if not validation["valid"]:
                raise ValueError(f"invalid maze matrix in file: {validation['error_message']}")
            result.update(success=True, maze_matrix=matrix)
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"failed to load JSON maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze matrix from a NumPy .npy file.

        Validates the file format and matrix integrity. Metadata is not loaded.
        Returns dict: success, maze_matrix (numpy.ndarray or None), error.
        """
        result = {"success": False, "maze_matrix": None, "error": None}
        try:
            if load_path is None:
                raise ValueError("load_path must not be None")
            path = Path(load_path)
            if path.suffix.lower() != ".npy":
                raise ValueError("load path must have a .npy extension")
            if not path.is_file():
                raise FileNotFoundError(f"file not found: {path}")
            with open(path, "rb") as handle:
                data = np.load(handle, allow_pickle=False)
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array")
            validation = MazeValidator().validate(data)
            if not validation["valid"]:
                raise ValueError(f"invalid maze matrix in file: {validation['error_message']}")
            result.update(success=True, maze_matrix=data)
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"failed to load maze: {exc}"
        return result
