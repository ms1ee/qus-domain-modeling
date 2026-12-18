"""Save, load and inspect maze data stored as .npy files with JSON metadata."""

import json
import os
from datetime import datetime

import numpy as np

from config import MAZE_FILE_EXTENSION, METADATA_FILE_EXTENSION, PATH, WALL
from maze_validator import MazeValidator


def _json_safe(value):
    """Convert values to JSON-serialisable Python types."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class DataManager:
    """Manages persistence of maze matrices in .npy format with .json metadata."""

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path
        self.load_path = load_path
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix to a .npy file plus a sidecar .json metadata file.

        Args:
            maze_matrix: 2-D numpy array of 0/1 values.
            save_path: destination path (".npy" appended if missing); defaults
                to the manager's save_path.
            metadata: optional dict stored alongside the maze.

        Returns:
            dict with success (bool), path, metadata_path and error (str or None).
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            target = save_path if save_path is not None else self.save_path
            if target is None:
                raise ValueError("save_path must be provided.")
            target = os.fspath(target)
            if not target.strip():
                raise ValueError("save_path must be a non-empty path string.")
            problems = self._validator.check_format(maze_matrix)
            if problems:
                raise ValueError("Cannot save invalid maze: " + "; ".join(problems))
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None.")

            if not target.endswith(MAZE_FILE_EXTENSION):
                target += MAZE_FILE_EXTENSION
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)

            maze = np.asarray(maze_matrix).astype(np.uint8)
            np.save(target, maze, allow_pickle=False)

            meta = self._build_metadata(maze, metadata)
            meta_path = target[: -len(MAZE_FILE_EXTENSION)] + METADATA_FILE_EXTENSION
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2)

            result.update(success=True, path=target, metadata_path=meta_path)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"Failed to save maze: {exc}"
        return result

    def load_maze(self, load_path=None):
        """Load a maze from a .npy file and parse its metadata.

        Returns:
            dict with success (bool), maze_matrix (uint8 ndarray or None),
            metadata (dict or None) and error (str or None).
        """
        result = {"success": False, "maze_matrix": None, "metadata": None, "error": None}
        try:
            source = load_path if load_path is not None else self.load_path
            if source is None:
                raise ValueError("load_path must be provided.")
            source = os.fspath(source)
            if not source.endswith(MAZE_FILE_EXTENSION):
                raise ValueError(
                    f"Unsupported file format for {source!r}; expected a .npy file."
                )
            if not os.path.isfile(source):
                raise FileNotFoundError(f"Maze file not found: {source}")
            try:
                maze = np.load(source, allow_pickle=False)
            except (ValueError, EOFError, OSError) as exc:
                raise ValueError(f"Corrupted or unreadable .npy file: {exc}") from exc

            problems = self._validator.check_format(maze)
            if problems:
                raise ValueError(
                    "Maze file failed integrity validation: " + "; ".join(problems)
                )
            maze = maze.astype(np.uint8)
            metadata = self._read_metadata(source, maze)
            result.update(success=True, maze_matrix=maze, metadata=metadata)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def _build_metadata(self, maze, metadata):
        rows, cols = maze.shape
        meta = {
            "format": "npy",
            "dtype": "uint8",
            "rows": int(rows),
            "columns": int(cols),
            "shape": [int(rows), int(cols)],
            "wall_count": int(np.count_nonzero(maze == WALL)),
            "path_cell_count": int(np.count_nonzero(maze == PATH)),
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        if metadata:
            for key, value in metadata.items():
                meta[str(key)] = _json_safe(value)
        return meta

    def _read_metadata(self, source, maze):
        """Read the sidecar JSON metadata, or auto-parse it from the matrix."""
        meta_path = source[: -len(MAZE_FILE_EXTENSION)] + METADATA_FILE_EXTENSION
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data["metadata_source"] = "file"
                    return data
            except (OSError, json.JSONDecodeError):
                pass
        rows, cols = maze.shape
        return {
            "metadata_source": "auto",
            "rows": int(rows),
            "columns": int(cols),
            "shape": [int(rows), int(cols)],
            "wall_count": int(np.count_nonzero(maze == WALL)),
            "path_cell_count": int(np.count_nonzero(maze == PATH)),
        }
