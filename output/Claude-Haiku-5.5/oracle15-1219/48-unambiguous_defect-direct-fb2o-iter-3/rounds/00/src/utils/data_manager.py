"""Saving, loading and validating maze data files (.npy with JSON metadata sidecar)."""

import datetime
import json
import os

import numpy as np

from config import MAZE_FORMAT_VERSION, METADATA_EXTENSION, NPY_EXTENSION
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices as .npy files with a .json metadata file next to them."""

    def __init__(self):
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze. Returns a dict with success, path, metadata_path and error."""
        result = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            if save_path is None or not str(save_path).strip():
                raise ValueError("save_path must be a non-empty path")
            check = self._validator.validate_format(maze_matrix)
            if not check["valid"]:
                raise ValueError(f"invalid maze matrix: {check['message']}")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")

            path = os.fspath(save_path)
            base, ext = os.path.splitext(path)
            if not ext:
                path = path + NPY_EXTENSION
            elif ext.lower() != NPY_EXTENSION:
                raise ValueError(f"save_path must use the {NPY_EXTENSION} extension, got {ext!r}")
            base = os.path.splitext(path)[0]

            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            arr = np.asarray(maze_matrix).astype(np.uint8)
            np.save(path, arr, allow_pickle=False)

            meta = {
                "format_version": MAZE_FORMAT_VERSION,
                "shape": list(arr.shape),
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "metadata": metadata if metadata is not None else {},
            }
            meta_path = base + METADATA_EXTENSION
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            result.update(success=True, path=path, metadata_path=meta_path)
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = f"save failed: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze. Returns a dict with success, maze_matrix, metadata and error."""
        result = {"success": False, "maze_matrix": None, "metadata": {}, "error": None}
        try:
            if load_path is None or not str(load_path).strip():
                raise ValueError("load_path must be a non-empty path")
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if os.path.splitext(path)[1].lower() != NPY_EXTENSION:
                raise ValueError(f"unsupported file format; expected a {NPY_EXTENSION} file")
            arr = np.load(path, allow_pickle=False)
            if not isinstance(arr, np.ndarray):
                raise ValueError("file does not contain a single array")
            check = self._validator.validate_format(arr)
            if not check["valid"]:
                raise ValueError(f"loaded data is not a valid maze: {check['message']}")
            result.update(
                success=True,
                maze_matrix=arr.astype(np.uint8),
                metadata=self._read_metadata(path),
            )
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = f"load failed: {exc}"
        return result

    def validate_maze_file(self, path, start_point=None, end_point=None):
        """Load a maze file and run full validation (including connectivity)."""
        loaded = self.load_maze(path)
        if not loaded["success"]:
            return {"valid": False, "errors": [loaded["error"]], "message": loaded["error"], "loaded": False}
        result = self._validator.validate(loaded["maze_matrix"], start_point, end_point)
        result["loaded"] = True
        result["metadata"] = loaded["metadata"]
        return result

    @staticmethod
    def _read_metadata(npy_path):
        meta_path = os.path.splitext(npy_path)[0] + METADATA_EXTENSION
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}
