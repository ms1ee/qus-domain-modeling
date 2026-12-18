"""Maze data persistence: saving and loading .npy files with JSON metadata."""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from config import MAZE_FILE_SUFFIX, METADATA_SUFFIX, PASSAGE, WALL
from maze_validator import MazeValidator


def _json_default(obj):
    """Convert numpy and other non-JSON types into serializable values."""
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    return str(obj)


class DataManager:
    """Saves and loads maze matrices with metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix as .npy and its metadata as a sidecar .json file.

        Args:
            maze_matrix: 2-D maze matrix of 0 and 1.
            save_path: Destination path; ".npy" is appended when no suffix is given.
            metadata: Optional dict of user metadata.

        Returns:
            dict: success, path, metadata_path, error.
        """
        validation = MazeValidator().validate(maze_matrix)
        if not validation["valid"]:
            return self._failure(f"invalid maze matrix: {validation['error_message']}")
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dictionary or None")
        try:
            path = Path(save_path)
        except TypeError:
            return self._failure("save_path must be a string or path-like object")
        if path.suffix == "":
            path = path.with_suffix(MAZE_FILE_SUFFIX)
        if path.suffix.lower() != MAZE_FILE_SUFFIX:
            return self._failure(f"save_path must end with {MAZE_FILE_SUFFIX}, got {path.suffix!r}")

        grid = np.asarray(maze_matrix).astype(np.uint8)
        meta_path = path.with_suffix(METADATA_SUFFIX)
        meta = self._build_metadata(grid, metadata)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, grid)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
        except OSError as exc:
            return self._failure(f"failed to save maze: {exc}")

        return {"success": True, "path": str(path), "metadata_path": str(meta_path), "error": None}

    def load_maze(self, load_path):
        """Load and validate a maze from a .npy file.

        Args:
            load_path: Path to a .npy file.

        Returns:
            dict: success, status ("loaded" or "failed"), maze_matrix
            (numpy.ndarray or None), metadata (dict), error.
        """
        try:
            path = Path(load_path)
        except TypeError:
            return self._load_failure("load_path must be a string or path-like object")
        if not path.exists():
            return self._load_failure(f"file not found: {path}")
        if not path.is_file():
            return self._load_failure(f"path is not a file: {path}")
        if path.suffix.lower() != MAZE_FILE_SUFFIX:
            return self._load_failure(f"unsupported file format {path.suffix!r}; expected {MAZE_FILE_SUFFIX}")

        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_failure(f"file is not a valid or intact .npy file: {exc}")
        if not isinstance(data, np.ndarray):
            return self._load_failure("file does not contain a single numpy array")

        validation = MazeValidator().validate(data)
        if not validation["valid"]:
            return self._load_failure(f"loaded data is not a valid maze: {validation['error_message']}")

        grid = data.astype(np.uint8)
        metadata = self._auto_metadata(grid)
        stored, warning = self._read_sidecar(path)
        metadata["stored_metadata"] = stored
        if warning:
            metadata["warning"] = warning

        return {
            "success": True,
            "status": "loaded",
            "maze_matrix": grid,
            "metadata": metadata,
            "error": None,
        }

    @staticmethod
    def _auto_metadata(grid):
        wall_count = int(np.count_nonzero(grid == WALL))
        return {
            "shape": [int(grid.shape[0]), int(grid.shape[1])],
            "wall_count": wall_count,
            "passage_count": int(grid.size - wall_count),
            "dtype": str(grid.dtype),
        }

    @staticmethod
    def _read_sidecar(path):
        meta_path = path.with_suffix(METADATA_SUFFIX)
        if not meta_path.exists():
            return {}, None
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {}, f"metadata file could not be parsed: {exc}"
        if not isinstance(data, dict):
            return {}, "metadata file does not contain a JSON object"
        return data, None

    @staticmethod
    def _build_metadata(grid, user_metadata):
        wall_count = int(np.count_nonzero(grid == WALL))
        return {
            "format_version": 1,
            "shape": [int(grid.shape[0]), int(grid.shape[1])],
            "wall_count": wall_count,
            "passage_count": int(grid.size - wall_count),
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "user_metadata": user_metadata or {},
        }

    @staticmethod
    def _failure(message):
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
