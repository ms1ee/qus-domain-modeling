"""Maze persistence in .npy format with .json metadata sidecars."""

from __future__ import annotations

import datetime
import json
import os
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import check_matrix
from maze_validator import MazeValidator


class DataManager:
    """Save and load maze matrices and their metadata."""

    name = "DataManager"
    FORMAT_VERSION = 1

    def __init__(self, save_path: Optional[str] = None, load_path: Optional[str] = None) -> None:
        self.save_path = save_path
        self.load_path = load_path

    def save(self, maze_matrix: Any, save_path: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze to ``<path>.npy`` with metadata in ``<path>.json``.

        Returns:
            dict with keys saved (bool), path, metadata_path, error.
        """
        target = save_path if save_path is not None else self.save_path
        if target is None:
            return self._save_failure("no save path specified")
        try:
            path = os.fspath(target)
        except TypeError:
            return self._save_failure(f"invalid save path: {target!r}")
        if not path.endswith(".npy"):
            path += ".npy"

        matrix, error = check_matrix(maze_matrix)
        if error is not None:
            return self._save_failure(error, path)
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dictionary or None", path)

        meta_path = os.path.splitext(path)[0] + ".json"
        payload = {
            "format_version": self.FORMAT_VERSION,
            "shape": [int(matrix.shape[0]), int(matrix.shape[1])],
            "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "metadata": metadata or {},
        }
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, matrix, allow_pickle=False)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, default=str)
        except (OSError, ValueError, TypeError) as exc:
            return self._save_failure(f"failed to save maze: {exc}", path)
        return {"saved": True, "path": path, "metadata_path": meta_path, "error": None}

    def load(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze from a ``.npy`` file.

        Returns:
            dict with keys loaded (bool), maze_matrix (uint8 ndarray or None),
            metadata (dict), path, error.
        """
        target = load_path if load_path is not None else self.load_path
        if target is None:
            return self._load_failure("no load path specified")
        try:
            path = os.fspath(target)
        except TypeError:
            return self._load_failure(f"invalid load path: {target!r}")
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}", path)
        if not path.endswith(".npy"):
            return self._load_failure("unsupported file format; expected a .npy file", path)
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:
            return self._load_failure(f"failed to read .npy file: {exc}", path)

        matrix, error = check_matrix(data)
        if error is not None:
            return self._load_failure(f"invalid maze data: {error}", path)

        metadata: Dict[str, Any] = {}
        warning = None
        meta_path = os.path.splitext(path)[0] + ".json"
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if isinstance(payload, dict) and isinstance(payload.get("metadata"), dict):
                    metadata = payload["metadata"]
            except (OSError, json.JSONDecodeError) as exc:
                warning = f"metadata could not be read: {exc}"

        return {
            "loaded": True,
            "maze_matrix": matrix,
            "metadata": metadata,
            "path": path,
            "error": None,
            "warning": warning,
        }

    def load_and_validate(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze and run full validation on it."""
        loaded = self.load(load_path)
        if not loaded["loaded"]:
            loaded["validation"] = None
            return loaded
        loaded["validation"] = MazeValidator().validate(loaded["maze_matrix"])
        return loaded

    @staticmethod
    def _save_failure(message: str, path: Optional[str] = None) -> Dict[str, Any]:
        return {"saved": False, "path": path, "metadata_path": None, "error": message}

    @staticmethod
    def _load_failure(message: str, path: Optional[str] = None) -> Dict[str, Any]:
        return {
            "loaded": False,
            "maze_matrix": None,
            "metadata": {},
            "path": path,
            "error": message,
            "warning": None,
        }
