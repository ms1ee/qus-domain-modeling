"""Saving and loading mazes as .npy files with JSON metadata sidecars."""

import json
import os
from datetime import datetime

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices (.npy) with metadata stored in a .meta.json sidecar."""

    def __init__(self, default_save_path="data/mazes"):
        self.default_save_path = default_save_path

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix and its metadata.

        Returns a dict with success (bool), file_path, metadata_path,
        and error_message (empty on success).
        """
        result = {"success": False, "file_path": "", "metadata_path": "", "error_message": ""}

        errors = MazeValidator().check_format(maze_matrix)
        if errors:
            result["error_message"] = "invalid maze data: " + "; ".join(errors)
            return result
        if metadata is not None and not isinstance(metadata, dict):
            result["error_message"] = "metadata must be a dict or None"
            return result

        if save_path is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            save_path = os.path.join(self.default_save_path, f"maze_{stamp}.npy")
        if not isinstance(save_path, str) or not save_path:
            result["error_message"] = "save path must be a non-empty string"
            return result
        if not save_path.lower().endswith(".npy"):
            save_path += ".npy"

        meta = dict(metadata or {})
        meta.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))
        meta_path = save_path[:-4] + ".meta.json"

        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            np.save(save_path, np.asarray(maze_matrix, dtype=np.uint8))
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            result["error_message"] = f"failed to save maze: {exc}"
            return result

        result.update(success=True, file_path=save_path, metadata_path=meta_path)
        return result

    def load_maze(self, load_path):
        """Load a maze from a .npy file.

        Returns a dict with:
          status: "success" or "failed"
          maze_matrix: numpy.ndarray or None
          metadata: dict (sidecar metadata plus auto-parsed shape info)
          validation: validator result dict (valid, error_messages) or None
          error_message: str (empty on success)
        """
        result = {
            "status": "failed",
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
            "error_message": "",
        }
        if not isinstance(load_path, str) or not load_path:
            result["error_message"] = "load path must be a non-empty string"
            return result
        if not load_path.lower().endswith(".npy"):
            result["error_message"] = "unsupported file format: expected a .npy file"
            return result
        if not os.path.isfile(load_path):
            result["error_message"] = f"file not found: {load_path}"
            return result

        try:
            arr = np.load(load_path, allow_pickle=False)
        except Exception as exc:  # noqa: BLE001 - any read failure is a corrupt file
            result["error_message"] = f"file is not a valid or intact .npy file: {exc}"
            return result

        validator = MazeValidator()
        errors = validator.check_format(arr)
        if errors:
            result["error_message"] = "invalid maze data: " + "; ".join(errors)
            return result

        metadata = self._read_metadata(load_path)
        metadata.update(
            {
                "rows": int(arr.shape[0]),
                "columns": int(arr.shape[1]),
                "dtype": str(arr.dtype),
            }
        )
        result.update(
            status="success",
            maze_matrix=arr,
            metadata=metadata,
            validation=validator.validate(arr),
        )
        return result

    @staticmethod
    def _read_metadata(npy_path):
        meta_path = npy_path[:-4] + ".meta.json"
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}
