"""Saving and loading of maze matrices."""

import json
import os

import numpy as np

from algorithms.grid_utils import coerce_maze


class DataManager:
    """Persist maze matrices as JSON and load them from NumPy files.

    Only the maze matrix is stored; metadata such as timings is not saved
    and is not restored on load.

    Attributes:
        save_path (str or None): path of the last successful save.
        load_path (str or None): path of the last load attempt.
        file_size (int): size in bytes of the last saved or loaded file.
        load_status (bool): True when the last load succeeded.
    """

    def __init__(self):
        self.save_path = None
        self.load_path = None
        self.file_size = 0
        self.load_status = False

    def save_maze(self, maze_matrix, save_path):
        """Save a maze to a .json file.

        Returns:
            dict with keys saved (bool), save_path (str), file_size (int), error.
        """
        result = {"saved": False, "save_path": save_path, "file_size": 0, "error": None}
        try:
            maze = coerce_maze(maze_matrix)
            path = str(save_path)
            if not path.lower().endswith(".json"):
                raise ValueError("save path must have a .json extension")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"maze_matrix": maze.tolist()}, handle)
            size = os.path.getsize(path)
            self.save_path = path
            self.file_size = size
            result.update(saved=True, save_path=path, file_size=size)
        except (ValueError, OSError, TypeError) as exc:
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze from a .npy file and validate its format and integrity.

        Returns:
            dict with keys maze_matrix (numpy.ndarray or None), load_status
            (bool), error (str or None).
        """
        self.load_path = str(load_path)
        self.load_status = False
        result = {"maze_matrix": None, "load_status": False, "error": None}
        try:
            if not self.load_path.lower().endswith(".npy"):
                raise ValueError("load path must have a .npy extension")
            if not os.path.isfile(self.load_path):
                raise ValueError(f"file not found: {self.load_path}")
            size = os.path.getsize(self.load_path)
            if size == 0:
                raise ValueError("file is empty")
            try:
                data = np.load(self.load_path, allow_pickle=False)
            except (ValueError, OSError, EOFError) as exc:
                raise ValueError(f"file is not a valid .npy array: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a numpy array")
            maze = coerce_maze(data)
            self.file_size = size
            self.load_status = True
            result.update(maze_matrix=maze, load_status=True)
        except ValueError as exc:
            result["error"] = f"failed to load maze: {exc}"
        return result

    def load_json_maze(self, load_path):
        """Load a maze saved by save_maze from a .json file."""
        self.load_path = str(load_path)
        self.load_status = False
        result = {"maze_matrix": None, "load_status": False, "error": None}
        try:
            if not self.load_path.lower().endswith(".json"):
                raise ValueError("load path must have a .json extension")
            with open(self.load_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                raise ValueError("JSON file does not contain a 'maze_matrix' entry")
            maze = coerce_maze(np.asarray(payload["maze_matrix"]))
            self.file_size = os.path.getsize(self.load_path)
            self.load_status = True
            result.update(maze_matrix=maze, load_status=True)
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            result["error"] = f"failed to load maze: {exc}"
        return result
