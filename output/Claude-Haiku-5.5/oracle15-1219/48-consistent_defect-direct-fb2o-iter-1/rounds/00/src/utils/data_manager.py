"""Maze persistence: JSON saving and validated NPY loading."""

import json
import os

import numpy as np

from config import JSON_EXTENSION, NPY_EXTENSION
from utils.grid import as_maze_array, require_binary


class DataManager:
    """Saves and loads maze matrices."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix to a .json file (metadata is not stored).

        Returns:
            dict with success, save_path, file_size_bytes and message.
        """
        path = str(save_path) if save_path is not None else ""
        try:
            if not path:
                raise ValueError("save_path must not be empty")
            if os.path.splitext(path)[1].lower() != JSON_EXTENSION:
                raise ValueError(f"save_path must end with {JSON_EXTENSION}")
            arr = as_maze_array(maze_matrix)
            require_binary(arr)
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": arr.astype(np.int64).tolist()}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            size = os.path.getsize(path)
            return {
                "success": True,
                "save_path": path,
                "file_size_bytes": size,
                "message": f"Saved maze {arr.shape} to {path} ({size} bytes)",
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "save_path": path,
                "file_size_bytes": 0,
                "message": f"Save failed: {exc}",
            }

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy file and validate its integrity.

        Returns:
            dict with success, maze_matrix (numpy.ndarray or None) and message.
            Metadata is not loaded.
        """
        path = str(load_path) if load_path is not None else ""
        try:
            if not path:
                raise ValueError("load_path must not be empty")
            if os.path.splitext(path)[1].lower() != NPY_EXTENSION:
                raise ValueError(f"unsupported file format; expected {NPY_EXTENSION}")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if os.path.getsize(path) == 0:
                raise ValueError("file is empty")
            arr = np.load(path, allow_pickle=False)
            if not isinstance(arr, np.ndarray):
                raise ValueError("file does not contain a single numpy array")
            arr = as_maze_array(arr)
            require_binary(arr)
            return {
                "success": True,
                "maze_matrix": arr,
                "message": f"Loaded maze {arr.shape} from {path}",
            }
        except (OSError, EOFError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "message": f"Load failed: {exc}",
            }
