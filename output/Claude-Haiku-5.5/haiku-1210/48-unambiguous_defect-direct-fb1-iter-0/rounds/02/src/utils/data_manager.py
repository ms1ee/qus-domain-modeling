"""Maze data persistence: .npy matrices with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from config import MAZE_FORMAT_VERSION
from maze_validator import MazeValidator, normalize_matrix


def _json_default(obj):
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    return str(obj)


def _fail(message):
    return {"success": False, "status": "failed", "error": message}


class DataManager:
    """Saves, loads and validates maze data files.

    A maze is stored as a ``.npy`` file (numpy binary, uint8 matrix). Metadata
    is stored next to it in a ``.json`` file with the same base name.
    """

    @staticmethod
    def _npy_path(save_path):
        root, ext = os.path.splitext(str(save_path))
        if ext.lower() == ".npy":
            return str(save_path)
        if ext == "" or ext.lower() == ".json":
            return root + ".npy"
        return None

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Returns:
            dict with success, status, error, path, metadata_path and shape.
        """
        if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
            return _fail("save_path must be a non-empty string")
        arr, err = normalize_matrix(maze_matrix)
        if err:
            return _fail(err)
        if metadata is not None and not isinstance(metadata, dict):
            return _fail("metadata must be a dictionary or None")

        npy_path = self._npy_path(save_path)
        if npy_path is None:
            return _fail("unsupported file extension; use .npy or .json")
        meta_path = os.path.splitext(npy_path)[0] + ".json"

        try:
            directory = os.path.dirname(os.path.abspath(npy_path))
            os.makedirs(directory, exist_ok=True)
            np.save(npy_path, arr, allow_pickle=False)
            sidecar = {
                "format": MAZE_FORMAT_VERSION,
                "shape": list(arr.shape),
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(sidecar, fh, indent=2, default=_json_default)
        except (OSError, TypeError, ValueError) as exc:
            return _fail(f"failed to save maze: {exc}")

        return {
            "success": True,
            "status": "saved",
            "error": None,
            "path": npy_path,
            "metadata_path": meta_path,
            "shape": list(arr.shape),
        }

    def load_maze(self, load_path):
        """Load a maze matrix and its metadata, then validate the matrix.

        Returns:
            dict with success, status, error, maze_matrix (uint8 array or None),
            metadata (dict), validation (validator result) and warnings (list).
        """
        if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
            return _fail("load_path must be a non-empty string")
        path = str(load_path)
        if not os.path.isfile(path):
            return _fail(f"file not found: {path}")
        try:
            raw = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return _fail(f"failed to read .npy file: {exc}")

        arr, err = normalize_matrix(raw)
        if err:
            return _fail(err)

        warnings = []
        metadata = {}
        meta_path = os.path.splitext(path)[0] + ".json"
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    metadata = data.get("metadata", {}) if isinstance(data.get("metadata", {}), dict) else {}
                else:
                    warnings.append("metadata file does not contain a JSON object")
            except (OSError, json.JSONDecodeError) as exc:
                warnings.append(f"metadata file could not be read: {exc}")

        validation = MazeValidator().validate(arr)
        return {
            "success": True,
            "status": "loaded",
            "error": None,
            "maze_matrix": arr,
            "metadata": metadata,
            "validation": validation,
            "warnings": warnings,
        }

    def validate_file(self, load_path):
        """Load a maze file and return only its validation result.

        Returns:
            Validator dict (valid, errors, error, message), or a failure dict
            with valid=False if the file could not be loaded.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {
                "valid": False,
                "errors": [loaded["error"]],
                "error": loaded["error"],
                "message": "Maze file could not be loaded.",
            }
        return loaded["validation"]
