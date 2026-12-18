"""Saving, loading and validating maze data files (.npy with optional .json metadata)."""

import json
import os

import numpy as np

from algorithms.grid_utils import ensure_binary, validate_maze_matrix
from config import DATA_DIR, DISCONNECTED_MAZE_PATH, PROJECT_ROOT
from maze_validator import MazeValidator


class DataManager:
    """Reads and writes maze matrices as .npy files."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to a .npy file.

        Metadata (a dict) is written next to the matrix as a .json file with
        the same base name.

        Returns:
            dict with success, path, metadata_path and message.
        """
        try:
            grid = validate_maze_matrix(maze_matrix)
            ensure_binary(grid)
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            path = os.path.abspath(str(save_path))
            if not path.endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            np.save(path, grid.astype(np.uint8), allow_pickle=False)
            metadata_path = None
            if metadata is not None:
                metadata_path = os.path.splitext(path)[0] + ".json"
                with open(metadata_path, "w", encoding="utf-8") as handle:
                    json.dump(metadata, handle, indent=2, default=str)
            return {
                "success": True,
                "path": path,
                "metadata_path": metadata_path,
                "message": f"Maze saved to {path}",
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "path": None,
                "metadata_path": None,
                "message": f"Failed to save maze: {exc}",
            }

    def load_maze(self, load_path):
        """Load and check a maze from a .npy file.

        Format problems (missing file, unreadable data, non-numeric or
        non-binary values) make success False. Connectivity problems are
        reported through the validation key while success stays True.

        Returns:
            dict with success, maze_matrix (uint8 array or None), metadata (dict),
            validation (dict from MazeValidator) and message.
        """
        path = os.path.abspath(str(load_path))
        if not os.path.isfile(path) and not path.endswith(".npy") and os.path.isfile(path + ".npy"):
            path += ".npy"
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return self._load_failure(f"cannot read numpy file {path}: {exc}")
        if not isinstance(data, np.ndarray):
            if hasattr(data, "close"):
                data.close()
            return self._load_failure("file must contain a single numpy array")
        try:
            grid = validate_maze_matrix(data)
            ensure_binary(grid)
        except (TypeError, ValueError) as exc:
            return self._load_failure(str(exc))

        metadata = self._read_metadata(path)
        validation = MazeValidator().validate(grid)
        if validation["valid"]:
            message = f"Maze loaded successfully from {path}"
        else:
            message = f"Maze loaded from {path} but failed validation: {validation['error_message']}"
        return {
            "success": True,
            "maze_matrix": grid.astype(np.uint8),
            "metadata": metadata,
            "validation": validation,
            "message": message,
        }

    def validate_file(self, load_path):
        """Load a maze file and return only its validation result."""
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"valid": False, "errors": [loaded["message"]], "error_message": loaded["message"],
                    "message": "Maze is invalid", "connected": None, "open_regions": None}
        return loaded["validation"]

    def load_disconnected_test_maze(self):
        """Load evaluation/inputs/disconnected_maze.npy relative to the project root."""
        return self.load_maze(os.path.join(PROJECT_ROOT, DISCONNECTED_MAZE_PATH))

    def default_save_path(self, name="maze"):
        """Return a default .npy path inside the configured data directory."""
        return os.path.join(DATA_DIR, f"{name}.npy")

    @staticmethod
    def _read_metadata(npy_path):
        meta_path = os.path.splitext(npy_path)[0] + ".json"
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                content = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {}
        return content if isinstance(content, dict) else {}

    @staticmethod
    def _load_failure(message):
        return {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
            "message": message,
        }
