"""Saving and loading of maze matrices with JSON metadata sidecars."""

import datetime
import json
from pathlib import Path

import numpy as np

from algorithms.search_common import validate_maze_array
from config import MAZE_FORMAT_VERSION, MAZE_FILE_SUFFIX, METADATA_SUFFIX
from maze_validator import MazeValidator


class DataManager:
    """Persist and restore mazes as .npy files with .json metadata.

    Attributes:
        save_path: last save path used.
        load_path: last load path used.
        load_status: "success" or a descriptive error message of the last load.
    """

    def __init__(self):
        self.save_path = None
        self.load_path = None
        self.load_status = "not loaded"
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix (.npy) and its metadata (.json sidecar).

        Args:
            maze_matrix: numpy.ndarray or list of 0/1 values.
            save_path: destination path; the .npy suffix is added when missing.
            metadata: optional dict stored alongside the maze.

        Returns:
            dict with success, file_path, metadata_path and metadata; on failure
            success is False with an ``error`` message.
        """
        self.save_path = str(save_path) if save_path is not None else None
        try:
            maze = validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc)}
        if save_path is None or str(save_path).strip() == "":
            return {"success": False, "error": "save_path must be a non-empty path"}
        if metadata is not None and not isinstance(metadata, dict):
            return {"success": False, "error": "metadata must be a dict or None"}

        path = Path(save_path)
        if path.suffix == "":
            path = path.with_suffix(MAZE_FILE_SUFFIX)
        if path.suffix.lower() != MAZE_FILE_SUFFIX:
            return {
                "success": False,
                "error": f"save_path must use the {MAZE_FILE_SUFFIX} format, got '{path.suffix}'",
            }

        meta = dict(metadata or {})
        meta.update(
            {
                "shape": list(maze.shape),
                "dtype": "uint8",
                "format_version": MAZE_FORMAT_VERSION,
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            }
        )
        meta_path = path.with_suffix(METADATA_SUFFIX)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return {"success": False, "error": f"Failed to write maze file: {exc}"}

        return {
            "success": True,
            "file_path": str(path),
            "metadata_path": str(meta_path),
            "metadata": meta,
        }

    def load_maze(self, load_path):
        """Load a .npy maze, validate its integrity and parse its metadata.

        Returns:
            dict with success, maze_matrix (uint8 ndarray or None), metadata
            (dict), load_status (str) and file_path.
        """
        self.load_path = str(load_path) if load_path is not None else None
        if load_path is None or str(load_path).strip() == "":
            return self._fail("load_path must be a non-empty path")
        path = Path(load_path)
        if not path.exists():
            return self._fail(f"File not found: {path}")
        if not path.is_file():
            return self._fail(f"Path is not a file: {path}")
        if path.suffix.lower() != MAZE_FILE_SUFFIX:
            return self._fail(
                f"Unsupported file format '{path.suffix}'; expected {MAZE_FILE_SUFFIX}"
            )
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._fail(f"File is not a valid .npy file or is corrupted: {exc}")
        if not isinstance(data, np.ndarray):
            return self._fail("Loaded file does not contain a numpy array")

        validation = self._validator.validate(data)
        if not validation["valid"]:
            return self._fail("Maze integrity check failed: " + "; ".join(validation["errors"]))

        metadata = self._read_metadata(path)
        metadata["shape"] = list(data.shape)
        metadata["dtype"] = str(data.dtype)
        self.load_status = "success"
        return {
            "success": True,
            "maze_matrix": data.astype(np.uint8),
            "metadata": metadata,
            "load_status": "success",
            "file_path": str(path),
        }

    def _fail(self, message):
        self.load_status = message
        return {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "load_status": message,
            "file_path": self.load_path,
        }

    @staticmethod
    def _read_metadata(path):
        meta_path = path.with_suffix(METADATA_SUFFIX)
        if not meta_path.is_file():
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            return {"metadata_error": f"Could not parse metadata: {exc}"}
        return data if isinstance(data, dict) else {}
