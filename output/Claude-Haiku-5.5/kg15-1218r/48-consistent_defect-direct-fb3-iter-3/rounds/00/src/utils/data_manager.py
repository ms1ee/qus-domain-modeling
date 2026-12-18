"""Saving and loading of maze matrices (JSON save, NPY load)."""

import json
import os

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persist and restore maze matrices."""

    def __init__(self):
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix to a JSON file.

        Only the maze matrix is stored; metadata is not saved.

        Returns:
            dict with success (bool), save_path, file_size_bytes and error.
        """
        result = {"success": False, "save_path": None, "file_size_bytes": 0, "error": None}
        if not isinstance(save_path, str) or not save_path.strip():
            result["error"] = "save_path must be a non-empty string"
            return result
        if os.path.splitext(save_path)[1].lower() != ".json":
            result["error"] = "save_path must end with the .json extension"
            return result
        report = self.validator.validate(maze_matrix)
        if not report["valid"]:
            result["error"] = f"Maze matrix is invalid: {report['error_message']}"
            return result

        payload = {"maze_matrix": np.asarray(maze_matrix).astype(np.int64).tolist()}
        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(save_path)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"Failed to save maze to {save_path!r}: {exc}"
            return result

        result.update({"success": True, "save_path": save_path, "file_size_bytes": size})
        return result

    def save_npy(self, maze_matrix, save_path):
        """Save a maze matrix to a numpy .npy file (convenience helper)."""
        result = {"success": False, "save_path": None, "file_size_bytes": 0, "error": None}
        if not isinstance(save_path, str) or not save_path.strip():
            result["error"] = "save_path must be a non-empty string"
            return result
        if os.path.splitext(save_path)[1].lower() != ".npy":
            result["error"] = "save_path must end with the .npy extension"
            return result
        report = self.validator.validate(maze_matrix)
        if not report["valid"]:
            result["error"] = f"Maze matrix is invalid: {report['error_message']}"
            return result
        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            np.save(save_path, np.asarray(maze_matrix), allow_pickle=False)
            size = os.path.getsize(save_path)
        except (OSError, ValueError) as exc:
            result["error"] = f"Failed to save maze to {save_path!r}: {exc}"
            return result
        result.update({"success": True, "save_path": save_path, "file_size_bytes": size})
        return result

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy file and validate its format.

        Returns:
            dict with maze_matrix (ndarray or None), success (bool) and error.
            Connectivity is not checked here, so disconnected mazes still load.
        """
        result = {"maze_matrix": None, "success": False, "error": None}
        if not isinstance(load_path, str) or not load_path.strip():
            result["error"] = "load_path must be a non-empty string"
            return result
        if os.path.splitext(load_path)[1].lower() != ".npy":
            result["error"] = "Unsupported file format: only .npy files can be loaded"
            return result
        if not os.path.isfile(load_path):
            result["error"] = f"File not found: {load_path}"
            return result
        try:
            data = np.load(load_path, allow_pickle=False)
        except Exception as exc:  # corrupted or unreadable file
            result["error"] = f"Failed to read {load_path!r}; file may be corrupted: {exc}"
            return result
        if not isinstance(data, np.ndarray):
            result["error"] = "Loaded file does not contain a single numpy array"
            return result
        report = self.validator.validate(data)
        if not report["valid"]:
            result["error"] = f"Loaded maze is invalid: {report['error_message']}"
            return result
        result.update({"maze_matrix": data, "success": True})
        return result

    def load_json(self, load_path):
        """Load a maze matrix saved by save_maze (.json)."""
        result = {"maze_matrix": None, "success": False, "error": None}
        if not isinstance(load_path, str) or os.path.splitext(load_path)[1].lower() != ".json":
            result["error"] = "load_path must be a .json file"
            return result
        if not os.path.isfile(load_path):
            result["error"] = f"File not found: {load_path}"
            return result
        try:
            with open(load_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            data = np.asarray(payload["maze_matrix"])
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            result["error"] = f"Failed to read {load_path!r}; file may be corrupted: {exc}"
            return result
        report = self.validator.validate(data)
        if not report["valid"]:
            result["error"] = f"Loaded maze is invalid: {report['error_message']}"
            return result
        result.update({"maze_matrix": data, "success": True})
        return result
