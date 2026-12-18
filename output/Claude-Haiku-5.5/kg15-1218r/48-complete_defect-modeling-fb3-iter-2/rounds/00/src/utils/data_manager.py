"""Saving and loading maze matrices in .npy format with JSON metadata."""

import datetime
import json
import os

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices (.npy) and metadata (.json sidecar file)."""

    def __init__(self, save_path=None, load_path=None):
        self.save_path = save_path
        self.load_path = load_path

    @staticmethod
    def _metadata_path(npy_path):
        """Return the JSON sidecar path associated with an .npy path."""
        return os.path.splitext(npy_path)[0] + ".json"

    def save(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Returns a dict with keys: success, path, metadata_path, error.
        """
        if not isinstance(save_path, str) or not save_path:
            return self._failure("save_path must be a non-empty string")
        validation = MazeValidator().validate(maze_matrix)
        if not validation["valid"]:
            return self._failure("Cannot save invalid maze: " + "; ".join(validation["errors"]))
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dictionary or None")

        path = save_path if save_path.lower().endswith(".npy") else save_path + ".npy"
        arr = np.asarray(maze_matrix).astype(np.uint8)
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr, allow_pickle=False)
            meta = dict(metadata) if metadata else {}
            meta.setdefault("created_at", datetime.datetime.now().isoformat())
            meta["rows"] = int(arr.shape[0])
            meta["columns"] = int(arr.shape[1])
            meta.setdefault("size", int(max(arr.shape)))
            meta_path = self._metadata_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return self._failure(f"Could not save maze to '{path}': {exc}")
        self.save_path = path
        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load(self, load_path):
        """Load a maze matrix from an .npy file.

        Returns a dict with keys: success, maze_matrix, metadata, load_status, error.
        """
        if not isinstance(load_path, str) or not load_path:
            return self._load_failure("load_path must be a non-empty string")
        if not load_path.lower().endswith(".npy"):
            return self._load_failure("Unsupported file format; expected a .npy file")
        if not os.path.isfile(load_path):
            return self._load_failure(f"File not found: '{load_path}'")
        try:
            arr = np.load(load_path, allow_pickle=False)
        except Exception as exc:
            return self._load_failure(f"File is corrupted or unreadable: {exc}")

        validation = MazeValidator().validate(arr)
        if not validation["valid"]:
            return self._load_failure("Invalid maze data: " + "; ".join(validation["errors"]))

        arr = np.asarray(arr).astype(np.uint8)
        metadata = self._parse_metadata(load_path, arr)
        self.load_path = load_path
        return {
            "success": True,
            "maze_matrix": arr,
            "metadata": metadata,
            "load_status": "success",
            "warnings": validation["warnings"],
            "error": None,
        }

    def _parse_metadata(self, npy_path, arr):
        """Read sidecar metadata if present, otherwise derive basic metadata."""
        meta = {"rows": int(arr.shape[0]), "columns": int(arr.shape[1]),
                "size": int(max(arr.shape))}
        meta_path = self._metadata_path(npy_path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    meta.update(stored)
            except (OSError, json.JSONDecodeError):
                meta["metadata_warning"] = "Metadata file could not be parsed"
        return meta

    @staticmethod
    def _failure(message):
        """Build a save failure result."""
        return {"success": False, "path": None, "metadata_path": None, "error": message}

    @staticmethod
    def _load_failure(message):
        """Build a load failure result."""
        return {"success": False, "maze_matrix": None, "metadata": None,
                "load_status": "failed", "warnings": [], "error": message}
