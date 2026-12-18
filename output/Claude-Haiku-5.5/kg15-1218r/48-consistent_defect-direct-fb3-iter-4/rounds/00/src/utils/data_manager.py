"""Maze data persistence: JSON saving and .npy loading with validation."""

import json
import os

import numpy as np

from algorithms.common import validate_maze_matrix

NPY_MAGIC = b"\x93NUMPY"


def _format_size(num_bytes):
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.2f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


class MazeDataManager:
    """Save and load maze matrices. Metadata is not stored or loaded."""

    def save_json(self, maze_matrix, save_path):
        """Save a maze matrix to a .json file.

        Returns:
            dict with keys: success, file_path, file_size_bytes, file_size, message.
        """
        result = {
            "success": False,
            "file_path": None,
            "file_size_bytes": 0,
            "file_size": "0 B",
            "message": "",
        }
        try:
            matrix = validate_maze_matrix(maze_matrix)
            path = os.fspath(save_path)
            if os.path.splitext(path)[1].lower() != ".json":
                raise ValueError("save_path must have a .json extension")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": matrix.astype(np.int64).tolist()}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(path)
            result.update(
                success=True,
                file_path=os.path.abspath(path),
                file_size_bytes=size,
                file_size=_format_size(size),
                message=f"Maze saved to {os.path.abspath(path)} ({_format_size(size)})",
            )
        except Exception as exc:  # noqa: BLE001
            result["message"] = f"Save failed: {exc}"
        return result

    def load_json(self, load_path):
        """Load a maze matrix from a .json file written by save_json.

        Returns:
            dict with keys: success, maze_matrix, message.
        """
        result = {"success": False, "maze_matrix": None, "message": ""}
        try:
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                raise ValueError("JSON file does not contain a 'maze_matrix' entry")
            matrix = validate_maze_matrix(np.array(payload["maze_matrix"]))
            result.update(success=True, maze_matrix=matrix, message=f"Loaded maze from {path}")
        except Exception as exc:  # noqa: BLE001
            result["message"] = f"Load failed: {exc}"
        return result

    def save_npy(self, maze_matrix, save_path):
        """Save a maze matrix in numpy binary (.npy) format."""
        result = {
            "success": False,
            "file_path": None,
            "file_size_bytes": 0,
            "file_size": "0 B",
            "message": "",
        }
        try:
            matrix = validate_maze_matrix(maze_matrix)
            path = os.fspath(save_path)
            if os.path.splitext(path)[1].lower() != ".npy":
                raise ValueError("save_path must have a .npy extension")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, matrix, allow_pickle=False)
            size = os.path.getsize(path)
            result.update(
                success=True,
                file_path=os.path.abspath(path),
                file_size_bytes=size,
                file_size=_format_size(size),
                message=f"Maze saved to {os.path.abspath(path)} ({_format_size(size)})",
            )
        except Exception as exc:  # noqa: BLE001
            result["message"] = f"Save failed: {exc}"
        return result

    def load_npy(self, load_path):
        """Load a maze matrix from a .npy file.

        Validates the file extension, the numpy magic header, and that the
        content is a non-empty, two-dimensional numeric array. Value range and
        connectivity are left to MazeValidator.

        Returns:
            dict with keys: success, maze_matrix, message.
        """
        result = {"success": False, "maze_matrix": None, "message": ""}
        try:
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if os.path.splitext(path)[1].lower() != ".npy":
                raise ValueError("file must have a .npy extension")
            with open(path, "rb") as handle:
                header = handle.read(len(NPY_MAGIC))
            if header != NPY_MAGIC:
                raise ValueError("file is not a valid .npy file (bad header)")
            array = np.load(path, allow_pickle=False)
            if not isinstance(array, np.ndarray):
                raise ValueError("npy file does not contain an array")
            if array.size == 0:
                raise ValueError("npy file contains an empty array")
            if array.ndim != 2:
                raise ValueError(f"maze must be 2-dimensional, got shape {array.shape}")
            if array.dtype.kind not in "biuf":
                raise ValueError(f"unsupported data type in npy file: {array.dtype}")
            result.update(success=True, maze_matrix=array, message=f"Loaded maze from {path}")
        except Exception as exc:  # noqa: BLE001
            result["message"] = f"Load failed: {exc}"
        return result
