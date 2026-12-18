"""Maze data persistence.

Mazes are stored as .npy files. Metadata is stored in a JSON sidecar file
with the same base name (``maze.npy`` -> ``maze.json``).
"""

import datetime
import json
import os

import numpy as np

from maze_validator import coerce_maze_matrix


class DataManager:
    """Saves and loads maze matrices together with metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: numpy.ndarray (or list) with values 0/1.
            save_path: destination path; ".npy" is appended when missing.
            metadata: optional JSON-serialisable dict.

        Returns a dict with keys: success, error, path, metadata_path, metadata.
        """
        arr, errors = coerce_maze_matrix(maze_matrix)
        if errors:
            return self._failure("; ".join(errors))
        if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
            return self._failure("save_path must be a non-empty string or path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dictionary or None")

        path = os.fspath(save_path)
        if not path.lower().endswith(".npy"):
            path += ".npy"
        meta = {
            "shape": [int(arr.shape[0]), int(arr.shape[1])],
            "open_cells": int(np.count_nonzero(arr == 0)),
            "wall_cells": int(np.count_nonzero(arr == 1)),
            "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        if metadata:
            meta.update(metadata)
        try:
            text = json.dumps(meta, indent=2)
        except (TypeError, ValueError) as exc:
            return self._failure(f"metadata is not JSON serializable: {exc}")

        meta_path = path[:-4] + ".json"
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr)
            with open(meta_path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as exc:
            return self._failure(f"could not save maze: {exc}")

        return {"success": True, "error": None, "path": path,
                "metadata_path": meta_path, "metadata": meta}

    def load_maze(self, load_path):
        """Load a maze from a .npy file and validate its integrity.

        Returns a dict with keys: success, error, message, maze_matrix,
        metadata. ``maze_matrix`` is None when loading failed.
        """
        result = {"success": False, "error": None, "message": "",
                  "maze_matrix": None, "metadata": {}}
        if not isinstance(load_path, (str, os.PathLike)) or not os.fspath(load_path).strip():
            return self._load_failure(result, "load_path must be a non-empty string or path")
        path = os.fspath(load_path)
        if not path.lower().endswith(".npy"):
            return self._load_failure(
                result, f"unsupported file format for {path!r}; expected .npy")
        if not os.path.isfile(path):
            return self._load_failure(result, f"file not found: {path}")
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:  # corrupted or non-numpy content
            return self._load_failure(result, f"corrupted or invalid numpy file: {exc}")
        if not isinstance(data, np.ndarray):
            return self._load_failure(result, "file does not contain a single numpy array")

        arr, errors = coerce_maze_matrix(data)
        if errors:
            return self._load_failure(result, "integrity validation failed: " + "; ".join(errors))

        metadata = {}
        warnings = []
        meta_path = path[:-4] + ".json"
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded_meta = json.load(handle)
                if isinstance(loaded_meta, dict):
                    metadata = loaded_meta
                    if "shape" in metadata and list(metadata["shape"]) != list(arr.shape):
                        warnings.append("metadata shape does not match the maze matrix")
                else:
                    warnings.append("metadata file does not contain a JSON object")
            except (OSError, ValueError):
                warnings.append("metadata file could not be parsed")
        else:
            metadata = {"shape": [int(arr.shape[0]), int(arr.shape[1])]}

        result.update({
            "success": True,
            "message": "maze loaded successfully" + (
                "; " + "; ".join(warnings) if warnings else ""),
            "maze_matrix": arr,
            "metadata": metadata,
        })
        return result

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message, "path": None,
                "metadata_path": None, "metadata": None}

    @staticmethod
    def _load_failure(result, message):
        result["error"] = message
        result["message"] = message
        result["success"] = False
        result["maze_matrix"] = None
        return result
