"""Save and load maze data as .npy files with optional .json metadata."""

import datetime
import json
import os
from typing import Any, Optional

import numpy as np

from maze_validator import MazeValidator


def _json_default(obj: Any):
    if hasattr(obj, "tolist"):
        return obj.tolist()
    return str(obj)


class DataManager:
    """Persist maze matrices.

    Mazes are stored as ``<name>.npy`` (uint8). Metadata, if provided, is stored
    beside it in ``<name>.json``.
    """

    def __init__(self):
        self.validator = MazeValidator()

    @staticmethod
    def _npy_path(path: str) -> str:
        return path if path.lower().endswith(".npy") else path + ".npy"

    @staticmethod
    def _metadata_path(npy_path: str) -> str:
        return os.path.splitext(npy_path)[0] + ".json"

    def save_maze(self, maze_matrix, save_path, metadata: Optional[dict] = None) -> dict:
        """Save a maze matrix and optional metadata.

        Returns:
            dict with success, error, maze_path, metadata_path, shape.
        """
        def fail(message: str) -> dict:
            return {"success": False, "error": message, "maze_path": None,
                    "metadata_path": None, "shape": None}

        if not isinstance(save_path, (str, os.PathLike)):
            return fail("save_path must be a string or path-like object")
        if metadata is not None and not isinstance(metadata, dict):
            return fail("metadata must be a dictionary or None")

        arr, errors = self.validator.inspect_matrix(maze_matrix)
        if arr is None:
            return fail("cannot save invalid maze: " + "; ".join(errors))

        npy_path = self._npy_path(os.fspath(save_path))
        meta_path = self._metadata_path(npy_path)
        try:
            directory = os.path.dirname(os.path.abspath(npy_path))
            os.makedirs(directory, exist_ok=True)
            np.save(npy_path, arr)

            meta = dict(metadata or {})
            meta.update({
                "rows": int(arr.shape[0]),
                "cols": int(arr.shape[1]),
                "format_version": 1,
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            })
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
        except (OSError, TypeError, ValueError) as exc:
            return fail(f"could not save maze: {exc}")

        return {
            "success": True,
            "error": None,
            "maze_path": npy_path,
            "metadata_path": meta_path,
            "shape": [int(arr.shape[0]), int(arr.shape[1])],
        }

    def load_maze(self, load_path) -> dict:
        """Load a maze matrix and its metadata sidecar (if present).

        A path without the .npy suffix is resolved to the matching .npy file,
        mirroring save_maze.

        Returns:
            dict with success, error, maze_matrix, metadata, warnings.
        """
        def fail(message: str) -> dict:
            return {"success": False, "error": message, "maze_matrix": None,
                    "metadata": None, "warnings": []}

        if not isinstance(load_path, (str, os.PathLike)):
            return fail("load_path must be a string or path-like object")
        path = os.fspath(load_path)
        if not path.lower().endswith(".npy") and not os.path.isfile(path):
            candidate = self._npy_path(path)
            if os.path.isfile(candidate):
                path = candidate
        if not os.path.isfile(path):
            return fail(f"file not found: {path}")
        if not path.lower().endswith(".npy"):
            return fail(f"unsupported file format for {path}; expected .npy")

        try:
            raw = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return fail(f"could not read maze file {path}: {exc}")

        arr, errors = self.validator.inspect_matrix(raw)
        if arr is None:
            return fail("loaded data is not a valid maze matrix: " + "; ".join(errors))

        warnings = []
        metadata = {}
        meta_path = self._metadata_path(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata = loaded
                else:
                    warnings.append("metadata file does not contain a JSON object; ignored")
            except (OSError, json.JSONDecodeError) as exc:
                warnings.append(f"could not read metadata file: {exc}")

        return {
            "success": True,
            "error": None,
            "maze_matrix": arr,
            "metadata": metadata,
            "warnings": warnings,
        }
