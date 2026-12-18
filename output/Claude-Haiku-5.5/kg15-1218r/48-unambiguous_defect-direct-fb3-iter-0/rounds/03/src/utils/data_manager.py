"""Maze persistence: .npy matrices with optional .json metadata."""

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from algorithms.common import check_maze
from config import DEFAULT_CONFIG
from maze_validator import MazeValidator

MAZE_EXT = DEFAULT_CONFIG["maze_file_extension"]
META_EXT = DEFAULT_CONFIG["metadata_file_extension"]


def _save_fail(message):
    return {"success": False, "path": None, "metadata_path": None, "message": message}


def _load_fail(message):
    return {"success": False, "maze_matrix": None, "metadata": {}, "message": message}


class DataManager:
    """Save and load mazes in .npy format with JSON metadata sidecars."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix.

        Parameters:
            maze_matrix: 2-D 0/1 maze.
            save_path: destination path; '.npy' is enforced as the suffix.
            metadata: optional dict stored in a sidecar '.json' file.

        Returns:
            dict with success, path, metadata_path and message.
        """
        if save_path is None or not str(save_path).strip():
            return _save_fail("save_path is required")
        if metadata is not None and not isinstance(metadata, dict):
            return _save_fail("metadata must be a dict or None")
        ok, msg, grid = check_maze(maze_matrix)
        if not ok:
            return _save_fail(f"cannot save invalid maze: {msg}")

        path = Path(str(save_path))
        if path.suffix.lower() != MAZE_EXT:
            path = path.with_suffix(MAZE_EXT)
        meta_path = path.with_suffix(META_EXT)

        meta = {
            "shape": [int(grid.shape[0]), int(grid.shape[1])],
            "dtype": "uint8",
            "saved_at": datetime.now().isoformat(timespec="seconds"),
        }
        if metadata:
            meta.update(metadata)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, grid, allow_pickle=False)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return _save_fail(f"failed to save maze: {exc}")

        return {
            "success": True,
            "path": str(path),
            "metadata_path": str(meta_path),
            "message": f"Maze saved to {path}",
        }

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata.

        Returns:
            dict with success, maze_matrix (uint8 ndarray or None), metadata
            (dict) and message.
        """
        if load_path is None or not str(load_path).strip():
            return _load_fail("load_path is required")
        path = Path(str(load_path))
        if not path.is_file():
            return _load_fail(f"file not found: {path}")
        if path.suffix.lower() != MAZE_EXT:
            return _load_fail(f"unsupported file format {path.suffix!r}; expected {MAZE_EXT}")
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:
            return _load_fail(f"failed to read {path}: {exc}")
        if not isinstance(data, np.ndarray):
            return _load_fail("file does not contain a single array")
        ok, msg, grid = check_maze(data)
        if not ok:
            return _load_fail(f"invalid maze data in {path}: {msg}")

        metadata = {}
        meta_path = path.with_suffix(META_EXT)
        if meta_path.is_file():
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                return _load_fail(f"failed to read metadata: {exc}")
            if not isinstance(loaded, dict):
                return _load_fail("metadata file must contain a JSON object")
            metadata = loaded

        return {
            "success": True,
            "maze_matrix": grid,
            "metadata": metadata,
            "message": f"Loaded maze from {path}",
        }

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze and run the validator on it (e.g. connectivity checks).

        Returns:
            dict with success (load status), maze_matrix, metadata, validation
            (validator result or None) and message.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {
                "success": False,
                "maze_matrix": None,
                "metadata": {},
                "validation": None,
                "message": loaded["message"],
            }
        validation = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        message = loaded["message"] + "; " + validation["message"]
        return {
            "success": True,
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
            "validation": validation,
            "message": message,
        }
