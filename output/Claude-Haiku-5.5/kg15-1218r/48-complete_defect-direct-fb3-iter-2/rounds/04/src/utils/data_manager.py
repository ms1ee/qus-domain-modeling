"""Saving and loading of maze matrices (.npy) with JSON metadata sidecars."""

import json
import os
from datetime import datetime

import numpy as np

from algorithms.common import to_maze_array
from config import METADATA_SUFFIX, PASSAGE


class DataManager:
    """Persists maze matrices and their metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to a .npy file with an accompanying metadata JSON file.

        Args:
            maze_matrix: maze as an ndarray of 0/1 values.
            save_path: destination path; ".npy" is appended if missing.
            metadata: optional dict stored alongside the maze.

        Returns:
            dict with success (bool), path, metadata_path and error.
        """
        try:
            grid = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._fail(f"invalid maze matrix: {exc}")
        if metadata is not None and not isinstance(metadata, dict):
            return self._fail("metadata must be a dict or None")
        if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
            return self._fail("save_path must be a non-empty path string")

        path = os.fspath(save_path)
        if not path.lower().endswith(".npy"):
            path += ".npy"
        meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, grid, allow_pickle=False)
            record = {
                "shape": list(grid.shape),
                "dtype": "uint8",
                "saved_at": datetime.now().isoformat(timespec="seconds"),
                "user_metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, default=str)
        except OSError as exc:
            return self._fail(f"could not write maze file: {exc}")

        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load_maze(self, load_path):
        """Load and validate a .npy maze file and parse its metadata.

        Returns:
            dict with success (bool), status ("loaded" or "failed"),
            maze_matrix (uint8 ndarray or None), metadata (dict) and error.
        """
        if not isinstance(load_path, (str, os.PathLike)):
            return self._load_failure("load_path must be a path string")
        path = os.fspath(load_path)
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        if not path.lower().endswith(".npy"):
            return self._load_failure("unsupported file format; expected a .npy file")
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_failure(f"file is corrupted or not a valid .npy file: {exc}")
        try:
            grid = to_maze_array(data)
        except (TypeError, ValueError) as exc:
            return self._load_failure(f"invalid maze data in file: {exc}")

        metadata = self._read_metadata(path)
        metadata.setdefault("shape", list(grid.shape))
        metadata.setdefault("dtype", "uint8")
        metadata["passage_cells"] = int(np.count_nonzero(grid == PASSAGE))
        metadata["wall_cells"] = int(grid.size - metadata["passage_cells"])

        return {
            "success": True,
            "status": "loaded",
            "maze_matrix": grid,
            "metadata": metadata,
            "error": None,
        }

    @staticmethod
    def _read_metadata(path):
        meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"metadata_warning": f"could not parse metadata file: {exc}"}
        return data if isinstance(data, dict) else {"metadata_warning": "metadata is not a JSON object"}

    @staticmethod
    def _fail(message):
        return {"success": False, "path": None, "metadata_path": None, "error": message}

    @staticmethod
    def _load_failure(message):
        return {
            "success": False,
            "status": "failed",
            "maze_matrix": None,
            "metadata": {},
            "error": message,
        }
