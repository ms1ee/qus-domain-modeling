"""Maze data saving (JSON) and loading (NumPy .npy)."""

import json
import os

import numpy as np

from config import JSON_EXTENSION, NPY_EXTENSION
from maze_validator import MazeValidator


class DataManager:
    """Save and load maze matrices."""

    def save_maze(self, maze_matrix, save_path):
        """Save the maze matrix to a .json file (metadata is not saved).

        Returns:
            dict with success, path, file_size_bytes and message.
        """
        result = {"success": False, "path": None, "file_size_bytes": 0, "message": ""}
        if not isinstance(save_path, (str, os.PathLike)):
            result["message"] = "save_path must be a string or path-like object."
            return result

        path = os.fspath(save_path)
        ext = os.path.splitext(path)[1]
        if ext == "":
            path += JSON_EXTENSION
        elif ext.lower() != JSON_EXTENSION:
            result["message"] = f"Maze data must be saved as a {JSON_EXTENSION} file, got '{ext}'."
            return result

        validation = MazeValidator().validate(maze_matrix)
        if not validation["valid"]:
            result["message"] = f"Maze is invalid and was not saved: {validation['message']}"
            return result

        payload = {"maze_matrix": np.asarray(maze_matrix).astype(np.int64).tolist()}
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh)
            size = os.path.getsize(path)
        except OSError as exc:
            result["message"] = f"Failed to write maze file: {exc}"
            return result

        result.update(
            success=True,
            path=os.path.abspath(path),
            file_size_bytes=size,
            message=f"Maze saved successfully ({size} bytes).",
        )
        return result

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy file and validate it.

        Returns:
            dict with success, maze_matrix (None on failure) and message.
        """
        result = {"success": False, "maze_matrix": None, "message": ""}
        if not isinstance(load_path, (str, os.PathLike)):
            result["message"] = "load_path must be a string or path-like object."
            return result

        path = os.fspath(load_path)
        if not os.path.isfile(path):
            result["message"] = f"File not found: {path}"
            return result
        if os.path.splitext(path)[1].lower() != NPY_EXTENSION:
            result["message"] = f"Maze data must be a {NPY_EXTENSION} file."
            return result

        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:  # noqa: BLE001 - any read failure is a format error
            result["message"] = f"File is not a valid .npy file or is corrupted: {exc}"
            return result

        if not isinstance(data, np.ndarray):
            result["message"] = "The .npy file does not contain a single array."
            return result

        validation = MazeValidator().validate(data)
        if not validation["valid"]:
            result["message"] = f"Loaded maze failed validation: {validation['message']}"
            return result

        result.update(
            success=True,
            maze_matrix=data,
            message=f"Maze loaded successfully from {path}.",
        )
        return result
