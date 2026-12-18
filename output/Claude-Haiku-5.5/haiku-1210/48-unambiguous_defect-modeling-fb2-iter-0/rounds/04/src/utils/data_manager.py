"""Maze persistence: .npy matrix files with JSON metadata sidecars."""

import json
import os

import numpy as np

from maze_validator import MazeValidator
from utils.grid import to_maze_array

MAZE_EXTENSION = ".npy"
METADATA_SUFFIX = "_meta.json"


def metadata_path_for(maze_path):
    """Return the JSON metadata path that belongs to a .npy maze file."""
    return maze_path[:-len(MAZE_EXTENSION)] + METADATA_SUFFIX


class DataManager:
    """Saves and loads mazes in .npy format with optional metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to a .npy file and its metadata to a .json sidecar.

        Args:
            maze_matrix: Maze array (0/1 values).
            save_path: Destination path ending in .npy.
            metadata: Optional dict of JSON-serializable entries.

        Returns:
            dict with saved (bool), save_path, metadata_path and error (str or None).
        """
        result = {"saved": False, "save_path": None, "metadata_path": None, "error": None}
        try:
            arr, error = to_maze_array(maze_matrix)
            if error:
                result["error"] = error
                return result
            if not isinstance(save_path, str) or not save_path.strip():
                result["error"] = "save_path must be a non-empty string"
                return result
            if not save_path.lower().endswith(MAZE_EXTENSION):
                result["error"] = f"save_path must end with '{MAZE_EXTENSION}'"
                return result
            if metadata is not None and not isinstance(metadata, dict):
                result["error"] = "metadata must be a dict or None"
                return result
            entries = dict(metadata) if metadata else {}
            try:
                json.dumps(entries)
            except (TypeError, ValueError) as exc:
                result["error"] = f"metadata is not JSON serializable: {exc}"
                return result

            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            with open(save_path, "wb") as handle:
                np.save(handle, arr)
            info = {
                "rows": int(arr.shape[0]),
                "columns": int(arr.shape[1]),
                "dtype": str(arr.dtype),
                "entries": entries,
            }
            meta_path = metadata_path_for(save_path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(info, handle, indent=2)
        except OSError as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result

        result.update(saved=True, save_path=save_path, metadata_path=meta_path)
        return result

    def load_maze(self, load_path):
        """Load a maze from a .npy file and read its metadata sidecar if present.

        Returns:
            dict with maze_matrix (array or None), metadata (dict), load_status
            (bool), validation (dict from MazeValidator or None) and error.
        """
        result = {"maze_matrix": None, "metadata": {}, "load_status": False,
                  "validation": None, "error": None}
        if not isinstance(load_path, str) or not load_path.strip():
            result["error"] = "load_path must be a non-empty string"
            return result
        if not os.path.isfile(load_path):
            result["error"] = f"file not found: {load_path}"
            return result
        if not load_path.lower().endswith(MAZE_EXTENSION):
            result["error"] = f"load_path must end with '{MAZE_EXTENSION}'"
            return result
        try:
            raw = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            result["error"] = f"failed to read maze file: {exc}"
            return result

        arr, error = to_maze_array(raw)
        if error:
            result["error"] = f"invalid maze data in file: {error}"
            return result

        metadata = {}
        meta_path = metadata_path_for(load_path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                result["error"] = f"failed to read metadata file: {exc}"
                return result
            if isinstance(payload, dict):
                metadata = payload.get("entries", payload)
                if not isinstance(metadata, dict):
                    metadata = {}

        result.update(maze_matrix=arr, metadata=metadata, load_status=True,
                      validation=MazeValidator().validate(arr))
        return result
