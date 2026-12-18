"""Maze data persistence in .npy format with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from algorithms.common import to_matrix
from config import Config

METADATA_SUFFIX = ".json"


class DataManager:
    """Save and load maze matrices.

    Each saved maze ``name.npy`` gets a sidecar ``name.json`` holding
    automatically derived metadata and user-supplied metadata. User metadata
    is stored both at the top level of the metadata and under the
    ``user_metadata`` key.

    Attributes:
        base_directory: directory against which relative paths are resolved.
        config: Config instance used for default settings.
    """

    def __init__(self, base_directory=None, config=None):
        self.config = config if config is not None else Config()
        self.base_directory = os.path.abspath(base_directory or os.getcwd())

    def _resolve(self, path):
        expanded = os.path.expanduser(str(path))
        if os.path.isabs(expanded):
            return expanded
        return os.path.join(self.base_directory, expanded)

    @staticmethod
    def _build_metadata(matrix):
        rows, cols = matrix.shape
        open_cells = int((matrix == 0).sum())
        return {
            "size": [int(rows), int(cols)],
            "shape": [int(rows), int(cols)],
            "dtype": str(matrix.dtype),
            "open_cells": open_cells,
            "wall_cells": int(matrix.size - open_cells),
        }

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and metadata.

        Args:
            maze_matrix: maze matrix (0 open, 1 wall).
            save_path: target path; ".npy" is appended if missing.
            metadata: optional dict of extra metadata.

        Returns:
            dict with keys: success, path, metadata_path, error.
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            matrix = to_matrix(maze_matrix)
            if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            path = self._resolve(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            np.save(path, matrix, allow_pickle=False)

            user_meta = dict(metadata or {})
            meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX
            info = self._build_metadata(matrix)
            info["created_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            for key, value in user_meta.items():
                if key not in ("size", "shape", "dtype", "open_cells", "wall_cells"):
                    info[key] = value
            info["user_metadata"] = user_meta
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(info, handle, indent=2, default=str)

            result.update(success=True, path=path, metadata_path=meta_path)
        except Exception as exc:  # report any failure without crashing
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load and validate a maze from a .npy file.

        Returns:
            dict with keys: success, status ("loaded" or "failed"),
            maze_matrix, metadata, error.
        """
        result = {
            "success": False,
            "status": "failed",
            "maze_matrix": None,
            "metadata": {},
            "error": None,
        }
        try:
            path = self._resolve(load_path)
            if not path.lower().endswith(".npy"):
                raise ValueError("unsupported file format: expected a .npy file")
            if not os.path.isfile(path):
                raise ValueError(f"file not found: {path}")
            try:
                data = np.load(path, allow_pickle=False)
            except Exception as exc:
                raise ValueError(
                    f"file is not a valid numpy file or is corrupted: {exc}"
                ) from None
            matrix = to_matrix(data)
            metadata = self._build_metadata(matrix)

            meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        saved = json.load(handle)
                    if isinstance(saved, dict):
                        metadata.update(saved)
                except (OSError, ValueError):
                    metadata["metadata_warning"] = "metadata sidecar could not be parsed"

            result.update(
                success=True, status="loaded", maze_matrix=matrix, metadata=metadata
            )
        except Exception as exc:
            result["error"] = str(exc)
        return result
