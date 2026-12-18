"""Maze data persistence in numpy (.npy) format with JSON metadata sidecars."""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from config import Config
from grid_utils import validate_maze_array


class DataManager:
    """Save and load maze matrices together with metadata."""

    @staticmethod
    def _npy_path(path):
        path = Path(path)
        if path.suffix.lower() != ".npy":
            path = Path(str(path) + ".npy")
        return path

    @staticmethod
    def _meta_path(npy_path):
        return npy_path.with_name(npy_path.name[:-4] + Config.METADATA_SUFFIX)

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "load_status": "failed",
            "path": None,
            "metadata_path": None,
            "maze_matrix": None,
            "metadata": {},
            "warnings": [],
            "error": message,
        }

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix as .npy with a .meta.json sidecar.

        Args:
            maze_matrix: 2-D maze array.
            save_path: destination path (".npy" appended when missing).
            metadata: optional dict of JSON-serializable metadata.

        Returns:
            dict with success, path, metadata_path, metadata, error.
        """
        try:
            maze = validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._failure(f"cannot save invalid maze: {exc}")
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dict or None")
        if save_path is None or str(save_path).strip() == "":
            return self._failure("save_path must be a non-empty path")

        path = self._npy_path(save_path)
        meta = dict(metadata or {})
        meta.update({
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "dtype": "uint8",
            "saved_at": datetime.now(timezone.utc).isoformat(),
        })
        meta_path = self._meta_path(path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            return self._failure(f"failed to save maze: {exc}")
        return {
            "success": True,
            "load_status": "saved",
            "path": str(path),
            "metadata_path": str(meta_path),
            "maze_matrix": None,
            "metadata": meta,
            "warnings": [],
            "error": None,
        }

    def load_maze(self, load_path):
        """Load and validate a maze from a .npy file.

        Returns:
            dict with success, load_status ("loaded" or "failed"), maze_matrix,
            metadata (auto-parsed), warnings and error.
        """
        if load_path is None or str(load_path).strip() == "":
            return self._failure("load_path must be a non-empty path")
        path = Path(load_path)
        if path.suffix.lower() != ".npy":
            return self._failure(f"unsupported file format '{path.suffix}'; expected .npy")
        if not path.is_file():
            return self._failure(f"file not found: {path}")
        try:
            raw = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._failure(f"file is not a valid or intact .npy file: {exc}")
        try:
            maze = validate_maze_array(raw)
        except (TypeError, ValueError) as exc:
            return self._failure(f"maze data is invalid: {exc}")

        metadata = {"shape": [int(maze.shape[0]), int(maze.shape[1])],
                    "dtype": str(raw.dtype)}
        warnings = []
        meta_path = self._meta_path(path)
        if meta_path.is_file():
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                warnings.append(f"metadata file could not be read: {exc}")
                stored = None
            if isinstance(stored, dict):
                if "shape" in stored and list(stored["shape"]) != list(maze.shape):
                    return self._failure(
                        f"integrity check failed: stored shape {stored['shape']} "
                        f"does not match data shape {list(maze.shape)}")
                metadata.update(stored)
        else:
            warnings.append("no metadata sidecar file found")

        return {
            "success": True,
            "load_status": "loaded",
            "path": str(path),
            "metadata_path": str(meta_path),
            "maze_matrix": maze,
            "metadata": metadata,
            "warnings": warnings,
            "error": None,
        }
