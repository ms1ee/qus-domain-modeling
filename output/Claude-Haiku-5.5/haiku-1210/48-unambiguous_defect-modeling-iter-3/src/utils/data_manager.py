"""Maze persistence: save/load .npy mazes with JSON metadata sidecars."""

from datetime import datetime
import json
import os

import numpy as np

from algorithms.common import validate_matrix
from maze_validator import MazeValidator


class DataManager:
    """Save, load and validate maze files.

    Attributes:
        save_path: default save path.
        load_path: default load path.
        file_format: storage format (only "npy" is supported).
    """

    SUPPORTED_FORMATS = ("npy",)

    def __init__(self, save_path=None, load_path=None, file_format="npy"):
        self.save_path = save_path
        self.load_path = load_path
        self.file_format = file_format
        self.validator = MazeValidator()

    def save(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix to a .npy file and metadata to a .json file.

        Returns:
            dict with success, save_path, metadata_path, error.
        """
        status = {"success": False, "save_path": None, "metadata_path": None, "error": None}
        try:
            path = save_path or self.save_path
            if not path or not isinstance(path, str):
                raise ValueError("save_path must be a non-empty string")
            if self.file_format not in self.SUPPORTED_FORMATS:
                raise ValueError(f"unsupported file format {self.file_format!r}")
            arr, errors = validate_matrix(maze_matrix)
            if errors:
                raise ValueError("invalid maze matrix: " + "; ".join(errors))
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")

            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr)

            meta = {
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "algorithm": "unknown",
                "extra_info": {},
            }
            if metadata:
                meta.update(metadata)
            meta_path = os.path.splitext(path)[0] + ".json"
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            status.update({"success": True, "save_path": path, "metadata_path": meta_path})
        except (OSError, ValueError, TypeError) as exc:
            status["error"] = str(exc)
        return status

    def load(self, load_path=None):
        """Load a maze matrix and its metadata.

        Returns:
            dict with success, maze_matrix, metadata, error.
        """
        status = {"success": False, "maze_matrix": None, "metadata": None, "error": None}
        try:
            path = load_path or self.load_path
            if not path or not isinstance(path, str):
                raise ValueError("load_path must be a non-empty string")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(".npy"):
                raise ValueError("unsupported file extension; expected .npy")
            raw = np.load(path, allow_pickle=False)
            arr, errors = validate_matrix(raw)
            if errors:
                raise ValueError("invalid maze data: " + "; ".join(errors))

            meta = {}
            meta_path = os.path.splitext(path)[0] + ".json"
            if os.path.isfile(meta_path):
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded_meta = json.load(handle)
                if isinstance(loaded_meta, dict):
                    meta = loaded_meta
            status.update({"success": True, "maze_matrix": arr, "metadata": meta})
        except (OSError, ValueError, TypeError) as exc:
            status["error"] = str(exc)
        return status

    def validate_file(self, path, start_point=None, end_point=None):
        """Load a maze file and validate its contents (including connectivity).

        Returns:
            dict with valid, errors, error_messages.
        """
        loaded = self.load(path)
        if not loaded["success"]:
            return {"valid": False, "errors": [loaded["error"]],
                    "error_messages": [loaded["error"]]}
        return self.validator.validate(loaded["maze_matrix"], start_point, end_point)
