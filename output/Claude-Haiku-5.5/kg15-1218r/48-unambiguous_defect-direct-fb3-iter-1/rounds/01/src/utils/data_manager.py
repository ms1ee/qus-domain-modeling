"""Maze persistence: .npy matrices with .json metadata sidecars."""

import datetime
import json
import os

import numpy as np

from maze_validator import MazeValidator


def _json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    return str(value)


def _ensure_npy_suffix(path):
    return path if path.lower().endswith(".npy") else path + ".npy"


class DataManager:
    """Saves, loads and validates maze data."""

    def __init__(self, validator=None):
        self._validator = validator if validator is not None else MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to <save_path>.npy with metadata in <save_path>.json.

        Returns:
            dict with keys: success, npy_path, metadata_path, error, message.
        """
        try:
            if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
                raise ValueError("save_path must be a non-empty string path")
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dictionary or None")
            validation = self._validator.validate(maze_matrix)
            if not validation["valid"]:
                raise ValueError(f"maze is invalid and was not saved: {validation['message']}")

            npy_path = _ensure_npy_suffix(os.fspath(save_path))
            meta_path = os.path.splitext(npy_path)[0] + ".json"
            directory = os.path.dirname(os.path.abspath(npy_path))
            os.makedirs(directory, exist_ok=True)

            array = np.asarray(maze_matrix, dtype=np.uint8)
            np.save(npy_path, array, allow_pickle=False)

            meta = {
                "shape": [int(array.shape[0]), int(array.shape[1])],
                "dtype": "uint8",
                "encoding": "0=path, 1=wall",
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            if metadata:
                meta.update(metadata)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)

            return {
                "success": True,
                "npy_path": npy_path,
                "metadata_path": meta_path,
                "error": None,
                "message": f"Maze saved to {npy_path}",
            }
        except (OSError, ValueError, TypeError) as exc:
            return {
                "success": False,
                "npy_path": None,
                "metadata_path": None,
                "error": str(exc),
                "message": f"Save failed: {exc}",
            }

    def load_maze(self, load_path):
        """Load a maze from a .npy file and validate it.

        Returns:
            dict with keys: success (bool, True when the file was loaded),
            maze_matrix (ndarray or None), metadata (dict), validation (dict),
            error (str or None).
        """
        failure = {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
        }
        try:
            if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
                raise ValueError("load_path must be a non-empty string path")
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise ValueError(f"file not found: {path}")
            if not path.lower().endswith(".npy"):
                raise ValueError("unsupported file format; expected a .npy file")
            array = np.load(path, allow_pickle=False)
            if not isinstance(array, np.ndarray):
                raise ValueError("file does not contain a single numpy array")
        except (OSError, ValueError, TypeError) as exc:
            failure["error"] = f"load failed: {exc}"
            return failure

        metadata = {}
        meta_path = os.path.splitext(path)[0] + ".json"
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded_meta = json.load(handle)
                if isinstance(loaded_meta, dict):
                    metadata = loaded_meta
            except (OSError, ValueError):
                metadata = {}

        validation = self._validator.validate(array)
        return {
            "success": True,
            "maze_matrix": array,
            "metadata": metadata,
            "validation": validation,
            "error": None,
        }
