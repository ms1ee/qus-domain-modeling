"""Save, load and validate maze data stored as .npy files.

Metadata is stored in a sidecar JSON file with the suffix ".meta.json"
next to the .npy file. Files without a sidecar load with empty stored
metadata.
"""

from __future__ import annotations

import datetime
import json
import os
import time

import numpy as np

from config import DEFAULT_SETTINGS
from maze_validator import check_maze_format

META_SUFFIX = ".meta.json"


class DataManager:
    """Manages maze files on disk."""

    def __init__(self, default_save_path=None):
        if default_save_path is None:
            default_save_path = DEFAULT_SETTINGS["default_save_path"]
        self.default_save_path = default_save_path

    def _resolve_path(self, save_path):
        if save_path is None or save_path == "":
            save_path = os.path.join(
                self.default_save_path, f"maze_{int(time.time() * 1000)}.npy"
            )
        path = os.fspath(save_path)
        if not path.lower().endswith(".npy"):
            path += ".npy"
        return path

    @staticmethod
    def _meta_path(npy_path):
        return os.path.splitext(npy_path)[0] + META_SUFFIX

    def save_maze(self, maze_matrix, save_path=None, metadata=None) -> dict:
        """Save a maze matrix to a .npy file with optional metadata.

        Returns:
            dict with keys success, file_path, file_size, metadata_path, error.
        """
        errors = check_maze_format(maze_matrix)
        if errors:
            return self._save_failure("; ".join(errors))
        if metadata is not None and not isinstance(metadata, dict):
            return self._save_failure("metadata must be a dictionary or None")
        try:
            path = self._resolve_path(save_path)
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            np.save(path, maze_matrix)
            meta_path = self._meta_path(path)
            meta = {
                "rows": int(maze_matrix.shape[0]),
                "cols": int(maze_matrix.shape[1]),
                "open_cells": int(np.count_nonzero(maze_matrix == 0)),
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
            }
            meta.update(metadata or {})
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
            file_size = os.path.getsize(path)
        except (OSError, TypeError, ValueError) as exc:
            return self._save_failure(f"failed to save maze: {exc}")
        return {
            "success": True,
            "file_path": path,
            "file_size": int(file_size),
            "metadata_path": meta_path,
            "error": None,
        }

    @staticmethod
    def _save_failure(message):
        return {
            "success": False,
            "file_path": None,
            "file_size": 0,
            "metadata_path": None,
            "error": message,
        }

    @staticmethod
    def _load_failure(message):
        return {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "file_size": 0,
            "file_path": None,
            "error": message,
        }

    def load_maze(self, load_path) -> dict:
        """Load and validate a maze stored as .npy.

        Returns:
            dict with keys success, maze_matrix, metadata, file_size,
            file_path, error.
        """
        if not isinstance(load_path, (str, os.PathLike)) or not str(load_path):
            return self._load_failure("load_path must be a non-empty string or path")
        path = os.fspath(load_path)
        if not os.path.isfile(path):
            return self._load_failure(f"file not found: {path}")
        if not path.lower().endswith(".npy"):
            return self._load_failure("unsupported file format: only .npy files can be loaded")
        try:
            matrix = np.load(path, allow_pickle=False)
        except Exception as exc:
            return self._load_failure(f"file is not a valid .npy file: {exc}")

        converted_from = None
        if (
            isinstance(matrix, np.ndarray)
            and matrix.size > 0
            and matrix.dtype.kind in "biuf"
            and matrix.dtype != np.uint8
            and np.isin(matrix, [0, 1]).all()
        ):
            converted_from = str(matrix.dtype)
            matrix = matrix.astype(np.uint8)

        errors = check_maze_format(matrix)
        if errors:
            return self._load_failure("integrity check failed: " + "; ".join(errors))

        stored = {}
        meta_path = self._meta_path(path)
        metadata_warning = None
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    stored = loaded
                else:
                    metadata_warning = "metadata file does not contain a JSON object"
            except (OSError, ValueError) as exc:
                metadata_warning = f"metadata file could not be read: {exc}"

        parsed = {
            "rows": int(matrix.shape[0]),
            "cols": int(matrix.shape[1]),
            "open_cells": int(np.count_nonzero(matrix == 0)),
            "wall_cells": int(np.count_nonzero(matrix == 1)),
            "converted_from": converted_from,
        }
        metadata = {**stored, **parsed}
        if metadata_warning:
            metadata["metadata_warning"] = metadata_warning
        return {
            "success": True,
            "maze_matrix": matrix,
            "metadata": metadata,
            "file_size": int(os.path.getsize(path)),
            "file_path": path,
            "error": None,
        }
