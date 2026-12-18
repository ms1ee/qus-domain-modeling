"""Saving and loading of maze matrices as .npy files with JSON metadata."""

import json
import os
from datetime import datetime, timezone

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices (.npy) with optional metadata (.json sidecar).

    Attributes:
        save_format: file format used for saving; only ".npy" is supported.
    """

    METADATA_SUFFIX = ".json"

    def __init__(self, save_format=".npy"):
        if save_format != ".npy":
            raise ValueError("only '.npy' is supported as the maze save format")
        self.save_format = save_format

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save the maze to ``save_path`` (.npy; added if no extension given).

        metadata: optional dict stored in a sidecar .json file.
        Returns dict with success, error, save_path, metadata_path.
        """
        result = {"success": False, "error": None, "save_path": None, "metadata_path": None}
        if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
            result["error"] = "save_path must be a non-empty string"
            return result
        if metadata is not None and not isinstance(metadata, dict):
            result["error"] = "metadata must be a dict or None"
            return result

        path = os.fspath(save_path)
        root, ext = os.path.splitext(path)
        if ext == "":
            path = path + self.save_format
            root = path[: -len(self.save_format)]
        elif ext.lower() != self.save_format:
            result["error"] = f"save_path must end with {self.save_format}, got {ext!r}"
            return result

        validation = MazeValidator(check_connectivity=False).validate(maze_matrix)
        if not validation["valid"]:
            result["error"] = validation["error"]
            return result

        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            matrix = np.asarray(maze_matrix).astype(np.uint8)
            np.save(path, matrix, allow_pickle=False)
            meta = {
                "shape": list(matrix.shape),
                "dtype": "uint8",
                "saved_at": datetime.now(timezone.utc).isoformat(),
                "format_version": 1,
                "metadata": metadata or {},
            }
            meta_path = root + self.METADATA_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result

        result.update({"success": True, "save_path": path, "metadata_path": meta_path})
        return result

    def load_maze(self, load_path):
        """Load a maze from a .npy file and its optional metadata sidecar.

        Returns dict with success, error, maze_matrix, metadata, load_path, validation.
        """
        result = {
            "success": False,
            "error": None,
            "maze_matrix": None,
            "metadata": {},
            "load_path": None,
            "validation": None,
        }
        if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
            result["error"] = "load_path must be a non-empty string"
            return result
        path = os.fspath(load_path)
        root, ext = os.path.splitext(path)
        if ext.lower() != self.save_format:
            result["error"] = f"load_path must end with {self.save_format}, got {ext!r}"
            return result
        if not os.path.isfile(path):
            result["error"] = f"file not found: {path}"
            return result

        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            result["error"] = f"failed to read npy file: {exc}"
            return result
        if not isinstance(data, np.ndarray):
            result["error"] = "npy file does not contain an array"
            return result

        metadata = {}
        meta_path = root + self.METADATA_SUFFIX
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                result["error"] = f"failed to read metadata file: {exc}"
                return result
            if isinstance(stored, dict):
                metadata = stored.get("metadata", stored) if isinstance(
                    stored.get("metadata", stored), dict
                ) else {}

        validation = MazeValidator(check_connectivity=False).validate(data)
        result.update(
            {
                "success": True,
                "maze_matrix": data,
                "metadata": metadata,
                "load_path": path,
                "validation": validation,
            }
        )
        return result
