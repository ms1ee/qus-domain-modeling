"""Saving and loading of maze matrices with JSON metadata sidecar files."""

import json
import os
from datetime import datetime

import numpy as np

from maze_validator import normalize_matrix


def _json_default(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"object of type {type(obj).__name__} is not JSON serializable")


class DataManager:
    """Persists maze matrices as .npy files with metadata in a companion .meta.json file."""

    METADATA_SUFFIX = ".meta.json"

    def __init__(self, default_directory=None):
        self.default_directory = default_directory

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: maze matrix to save (must be valid).
            save_path: destination path; ".npy" is appended when missing.
            metadata: optional dict (e.g. size, algorithm, start_point, end_point).

        Returns:
            dict with keys: success, message, save_path, metadata_path.
        """
        result = {"success": False, "message": "", "save_path": None, "metadata_path": None}

        arr, errors = normalize_matrix(maze_matrix)
        if errors:
            result["message"] = "cannot save invalid maze: " + "; ".join(errors)
            return result

        if not isinstance(save_path, str) or not save_path.strip():
            result["message"] = "save_path must be a non-empty string"
            return result

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        if self.default_directory and not os.path.isabs(path):
            path = os.path.join(self.default_directory, path)

        meta = {}
        if metadata is not None:
            if not isinstance(metadata, dict):
                result["message"] = "metadata must be a dict"
                return result
            meta.update(metadata)
        meta.setdefault("shape", list(arr.shape))
        meta.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))

        meta_path = os.path.splitext(path)[0] + self.METADATA_SUFFIX
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr, allow_pickle=False)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=_json_default)
        except (OSError, TypeError, ValueError) as exc:
            result["message"] = f"failed to save maze: {exc}"
            return result

        result.update(success=True, message="maze saved", save_path=path, metadata_path=meta_path)
        return result

    def load_maze(self, load_path):
        """Load and validate a maze saved in .npy format.

        Returns:
            dict with keys: success, message, maze_matrix, metadata, load_status
            (load_status is a dict with success and message).
        """
        result = {
            "success": False,
            "message": "",
            "maze_matrix": None,
            "metadata": {},
            "load_status": {"success": False, "message": ""},
        }

        def fail(message):
            result["message"] = message
            result["load_status"] = {"success": False, "message": message}
            return result

        if not isinstance(load_path, str) or not load_path.strip():
            return fail("load_path must be a non-empty string")
        if not load_path.lower().endswith(".npy"):
            return fail(f"unsupported file format for {load_path!r}; expected a .npy file")
        if self.default_directory and not os.path.isabs(load_path) and not os.path.exists(load_path):
            candidate = os.path.join(self.default_directory, load_path)
            if os.path.exists(candidate):
                load_path = candidate
        if not os.path.isfile(load_path):
            return fail(f"file not found: {load_path}")
        if os.path.getsize(load_path) == 0:
            return fail(f"file is empty: {load_path}")

        try:
            data = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return fail(f"corrupted or invalid numpy file: {exc}")

        arr, errors = normalize_matrix(data)
        if errors:
            return fail("invalid maze data: " + "; ".join(errors))

        metadata = {"shape": list(arr.shape), "source_path": load_path}
        meta_path = os.path.splitext(load_path)[0] + self.METADATA_SUFFIX
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata.update(loaded)
            except (OSError, json.JSONDecodeError):
                metadata["metadata_warning"] = "metadata file exists but could not be parsed"

        result.update(
            success=True,
            message="maze loaded successfully",
            maze_matrix=arr,
            metadata=metadata,
        )
        result["load_status"] = {"success": True, "message": "maze loaded successfully"}
        return result
