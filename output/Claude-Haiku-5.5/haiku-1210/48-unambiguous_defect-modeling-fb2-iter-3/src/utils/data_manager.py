"""Saving and loading maze matrices (.npy) with JSON metadata sidecar files."""

import json
import os
from datetime import datetime, timezone

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persists maze data.

    Attributes:
        base_path: Directory used to resolve relative file paths.
    """

    def __init__(self, base_path="."):
        self.base_path = str(base_path)

    def _resolve(self, path):
        path = os.fspath(path)
        if not os.path.isabs(path):
            path = os.path.join(self.base_path, path)
        return os.path.normpath(path)

    @staticmethod
    def _metadata_path(npy_path):
        return os.path.splitext(npy_path)[0] + ".json"

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze as .npy and its metadata as a .json sidecar.

        Returns:
            dict: success, path, metadata_path, error.
        """
        def fail(message):
            return {"success": False, "path": None, "metadata_path": None, "error": message}

        try:
            raw_path = os.fspath(save_path)
        except TypeError:
            return fail("save_path must be a string or path-like object")
        errors = MazeValidator.check_structure(maze_matrix)
        if errors:
            return fail("; ".join(errors))
        if metadata is not None and not isinstance(metadata, dict):
            return fail("metadata must be a dict or None")

        path = self._resolve(raw_path)
        if not path.endswith(".npy"):
            path += ".npy"
        arr = np.asarray(maze_matrix).astype(np.uint8)
        meta = dict(metadata or {})
        meta.update({
            "rows": int(arr.shape[0]),
            "columns": int(arr.shape[1]),
            "saved_at": datetime.now(timezone.utc).isoformat(),
        })
        meta_path = self._metadata_path(path)
        try:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            np.save(path, arr, allow_pickle=False)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return fail(f"failed to save maze: {exc}")
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata.

        Returns:
            dict: success, maze_matrix (uint8 ndarray or None), metadata (dict),
                  path, error.
        """
        def fail(message, path=None):
            return {"success": False, "maze_matrix": None, "metadata": {},
                    "path": path, "error": message}

        try:
            path = self._resolve(load_path)
        except TypeError:
            return fail("load_path must be a string or path-like object")
        if not os.path.isfile(path):
            return fail(f"file not found: {path}", path)
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return fail(f"failed to read '{path}': {exc}", path)
        if not isinstance(data, np.ndarray):
            if hasattr(data, "close"):
                data.close()
            return fail("file does not contain a single array", path)
        errors = MazeValidator.check_structure(data)
        if errors:
            return fail("; ".join(errors), path)

        metadata = {}
        meta_path = self._metadata_path(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata = loaded
            except (OSError, json.JSONDecodeError):
                metadata = {"metadata_error": f"could not parse {meta_path}"}
        return {"success": True, "maze_matrix": data.astype(np.uint8),
                "metadata": metadata, "path": path, "error": None}

    def validate_file(self, load_path, start_point=None, end_point=None, strict_mode=True):
        """Load a maze file and run MazeValidator on it.

        Returns:
            dict: load_success, valid, errors, warnings, maze_matrix, metadata, error.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"load_success": False, "valid": False, "errors": [loaded["error"]],
                    "warnings": [], "maze_matrix": None, "metadata": {},
                    "error": loaded["error"]}
        report = MazeValidator(strict_mode=strict_mode).validate(
            loaded["maze_matrix"], start_point, end_point)
        return {"load_success": True, "valid": report["valid"], "errors": report["errors"],
                "warnings": report["warnings"], "maze_matrix": loaded["maze_matrix"],
                "metadata": loaded["metadata"], "error": None}
