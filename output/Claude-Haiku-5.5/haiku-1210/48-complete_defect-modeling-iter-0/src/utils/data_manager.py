"""Saving and loading of maze matrices with JSON metadata sidecars."""
import datetime
import json
import os

import numpy as np

from maze_validator import MazeValidator, check_matrix_format

META_SUFFIX = ".meta.json"


class DataManager:
    """Persists maze matrices as .npy files with optional metadata."""

    def __init__(self):
        self.save_path = None
        self.load_path = None

    def save(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to ``save_path`` (.npy) plus a ``.meta.json`` sidecar.

        Args:
            maze_matrix: numpy array of 0/1.
            save_path: destination path; ".npy" is appended when missing.
            metadata: optional dict (may contain "algorithm" and custom fields).

        Returns:
            dict with success (bool), path, metadata_path and error.
        """
        errors = check_matrix_format(maze_matrix)
        if errors:
            return self._save_failure(errors[0])
        if not isinstance(save_path, str) or not save_path.strip():
            return self._save_failure("save_path must be a non-empty string")
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dict or None")

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        meta_path = path[:-len(".npy")] + META_SUFFIX
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            matrix = np.asarray(maze_matrix).astype(np.uint8)
            np.save(path, matrix, allow_pickle=False)
            meta = self._build_metadata(matrix, metadata)
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            return self._save_failure(f"could not save maze: {exc}")

        self.save_path = path
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load(self, load_path):
        """Load a .npy maze file and parse its metadata.

        Returns:
            dict with maze_matrix (ndarray or None), load_status (str),
            metadata (dict or None) and error (str or None).
        """
        if not isinstance(load_path, str) or not load_path.strip():
            return self._load_failure("load_path must be a non-empty string")
        self.load_path = load_path
        if not load_path.lower().endswith(".npy"):
            return self._load_failure("unsupported file format: expected a .npy file")
        if not os.path.isfile(load_path):
            return self._load_failure(f"file not found: {load_path}")
        try:
            data = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_failure(f"corrupted or unreadable numpy file: {exc}")
        if not isinstance(data, np.ndarray):
            return self._load_failure("file does not contain a single numpy array")
        errors = check_matrix_format(data)
        if errors:
            return self._load_failure(errors[0])

        matrix = data.astype(np.uint8)
        metadata = self._read_metadata(load_path, matrix)
        return {
            "maze_matrix": matrix,
            "load_status": "success",
            "metadata": metadata,
            "error": None,
        }

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze and run full validation (format, points, connectivity).

        Returns:
            dict combining load result and validation: load_status, valid,
            error_messages, maze_matrix, metadata.
        """
        loaded = self.load(load_path)
        if loaded["error"] is not None:
            return {
                "load_status": loaded["load_status"],
                "valid": False,
                "error_messages": [loaded["error"]],
                "maze_matrix": None,
                "metadata": None,
            }
        report = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        return {
            "load_status": loaded["load_status"],
            "valid": report["valid"],
            "error_messages": report["error_messages"],
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
        }

    @staticmethod
    def _build_metadata(matrix, metadata):
        custom = dict(metadata or {})
        algorithm = custom.pop("algorithm", None)
        return {
            "size": list(matrix.shape),
            "algorithm": algorithm,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "custom_fields": custom,
        }

    @staticmethod
    def _read_metadata(load_path, matrix):
        metadata = {
            "size": list(matrix.shape),
            "algorithm": None,
            "created_at": None,
            "custom_fields": {},
        }
        meta_path = load_path[:-len(".npy")] + META_SUFFIX
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as fh:
                    stored = json.load(fh)
                if isinstance(stored, dict):
                    metadata.update({k: v for k, v in stored.items() if k in metadata})
            except (OSError, ValueError):
                pass
        return metadata

    @staticmethod
    def _save_failure(message):
        return {"success": False, "path": None, "metadata_path": None, "error": message}

    @staticmethod
    def _load_failure(message):
        return {
            "maze_matrix": None,
            "load_status": f"failed: {message}",
            "metadata": None,
            "error": message,
        }
