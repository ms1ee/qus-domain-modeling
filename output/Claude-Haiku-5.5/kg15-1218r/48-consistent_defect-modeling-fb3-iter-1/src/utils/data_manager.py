"""Saving and loading of maze matrices (JSON save, NPY/JSON load)."""

import json
import os

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices to disk and loads them back with validation."""

    def __init__(self):
        self.supported_formats = [".npy", ".json"]
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as a JSON file.

        Returns:
            dict with keys: success, status, save_path, file_size, error.
        """
        try:
            if not isinstance(save_path, str) or not save_path:
                raise ValueError("save_path must be a non-empty string")
            extension = os.path.splitext(save_path)[1].lower()
            if extension != ".json":
                raise ValueError(f"unsupported save format '{extension or 'none'}'; use .json")
            report = self.validator.validate(maze_matrix)
            if not report["valid"]:
                raise ValueError("cannot save invalid maze: " + "; ".join(report["error_messages"]))

            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            payload = {"format_version": 1, "maze_matrix": maze_matrix.tolist()}
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            return {
                "success": True,
                "status": "saved",
                "save_path": save_path,
                "file_size": os.path.getsize(save_path),
                "error": None,
            }
        except (ValueError, TypeError, OSError) as exc:
            return {
                "success": False,
                "status": "failed",
                "save_path": save_path,
                "file_size": 0,
                "error": str(exc),
            }

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy (or .json) file and validate it.

        Returns:
            dict with keys: success, maze_matrix, status, error.
        """
        try:
            extension = os.path.splitext(load_path)[1].lower()
            if extension not in self.supported_formats:
                raise ValueError(f"unsupported file format '{extension or 'none'}'")
            if not os.path.isfile(load_path):
                raise FileNotFoundError(f"file not found: {load_path}")

            if extension == ".npy":
                matrix = np.load(load_path, allow_pickle=False)
            else:
                with open(load_path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, dict) or "maze_matrix" not in data:
                    raise ValueError("invalid JSON maze file: missing 'maze_matrix' key")
                matrix = np.array(data["maze_matrix"])

            if not isinstance(matrix, np.ndarray):
                raise ValueError("file does not contain an array")
            report = self.validator.validate(matrix)
            if not report["valid"]:
                raise ValueError("loaded maze failed validation: " + "; ".join(report["error_messages"]))
            return {
                "success": True,
                "maze_matrix": matrix,
                "status": "loaded",
                "error": None,
            }
        except (OSError, ValueError, TypeError, EOFError, FileNotFoundError) as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "status": "failed",
                "error": str(exc),
            }
