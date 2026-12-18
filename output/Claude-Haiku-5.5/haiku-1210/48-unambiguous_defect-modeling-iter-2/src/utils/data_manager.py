"""Maze persistence: .npy matrices with JSON metadata sidecar files."""

import json
import os
from datetime import datetime

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Saves and loads mazes. Matrices are stored as .npy; metadata as a .json sidecar."""

    file_format = "npy"

    def __init__(self):
        self.structure_validator = MazeValidator(check_connectivity=False)
        self.full_validator = MazeValidator(check_connectivity=True)

    def save_maze(self, maze_matrix, save_path, metadata=None) -> dict:
        result = {"success": False, "file_path": None, "metadata_path": None, "error": None}
        if not isinstance(save_path, str) or not save_path.strip():
            result["error"] = "save_path must be a non-empty string"
            return result
        if metadata is not None and not isinstance(metadata, dict):
            result["error"] = "metadata must be a dict or None"
            return result
        validation = self.structure_validator.validate(maze_matrix)
        if not validation["valid"]:
            result["error"] = "invalid maze: " + "; ".join(validation["error_messages"])
            return result

        maze = np.asarray(maze_matrix).astype(np.uint8)
        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        meta_path = os.path.splitext(path)[0] + ".json"
        extra = dict(metadata) if metadata else {}
        record = {
            "algorithm": str(extra.pop("algorithm", "unknown")),
            "size": [int(maze.shape[0]), int(maze.shape[1])],
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "extra_info": extra,
        }
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(record, fh, indent=2, default=str)
        except OSError as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result

        result.update({"success": True, "file_path": path, "metadata_path": meta_path})
        return result

    def load_maze(self, load_path) -> dict:
        """Load a maze. load_status is one of: loaded, loaded_with_errors,
        file_not_found, read_error, invalid_format, not_loaded."""
        result = {"success": False, "maze_matrix": None, "metadata": None,
                  "validation": None, "load_status": "not_loaded", "error": None}
        if not isinstance(load_path, str) or not load_path.strip():
            result["error"] = "load_path must be a non-empty string"
            return result
        if not os.path.isfile(load_path):
            result["error"] = f"file not found: {load_path}"
            result["load_status"] = "file_not_found"
            return result
        try:
            data = np.load(load_path, allow_pickle=False)
        except Exception as exc:  # unreadable or not a numpy file
            result["error"] = f"could not read file as numpy array: {exc}"
            result["load_status"] = "read_error"
            return result
        if not isinstance(data, np.ndarray):
            close = getattr(data, "close", None)
            if callable(close):
                close()
            result["error"] = "file does not contain a single numpy array"
            result["load_status"] = "invalid_format"
            return result

        structural = self.structure_validator.validate(data)
        if not structural["valid"]:
            result["error"] = "invalid maze format: " + "; ".join(structural["error_messages"])
            result["load_status"] = "invalid_format"
            return result

        validation = self.full_validator.validate(data)
        result.update({
            "success": True,
            "maze_matrix": np.asarray(data).astype(np.uint8),
            "metadata": self._read_metadata(load_path),
            "validation": validation,
            "load_status": "loaded" if validation["valid"] else "loaded_with_errors",
        })
        return result

    def validate_file(self, load_path) -> dict:
        """Load a file and return its validation result (valid, error_messages)."""
        loaded = self.load_maze(load_path)
        if loaded["validation"] is not None:
            return loaded["validation"]
        return {"valid": False, "error_messages": [loaded["error"]]}

    @staticmethod
    def _read_metadata(load_path):
        meta_path = os.path.splitext(load_path)[0] + ".json"
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}
