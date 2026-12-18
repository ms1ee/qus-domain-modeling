"""Save and load maze matrices with JSON metadata sidecar files."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from algorithms.common import to_maze_array
from config import (
    DEFAULT_DATA_DIR,
    MAZE_FILE_EXTENSION,
    METADATA_SUFFIX,
    UNKNOWN_ALGORITHM,
)


class DataManager:
    """Persist maze matrices (.npy) with metadata (.meta.json).

    Relative paths are resolved against base_path; absolute paths are used as-is.
    """

    def __init__(self, base_path: str = DEFAULT_DATA_DIR):
        self.base_path = str(base_path)

    def _resolve(self, path) -> Path:
        if not isinstance(path, (str, Path)):
            raise TypeError("path must be a string or pathlib.Path")
        p = Path(path)
        return p if p.is_absolute() else Path(self.base_path) / p

    def save_maze(self, maze_matrix, save_path, metadata=None) -> dict:
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: 2D matrix of 0/1 values.
            save_path: destination path; ".npy" is appended if missing.
            metadata: optional dict. Keys "created_at" and "algorithm" are
                promoted to top-level fields; other keys go to "extra".

        Returns:
            dict with success (bool), path (str or None), error (str or None).
        """
        try:
            maze = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "path": None, "error": str(exc)}
        if metadata is not None and not isinstance(metadata, dict):
            return {"success": False, "path": None, "error": "metadata must be a dict or None"}
        try:
            target = self._resolve(save_path)
        except TypeError as exc:
            return {"success": False, "path": None, "error": str(exc)}
        if target.suffix.lower() != MAZE_FILE_EXTENSION:
            target = target.with_name(target.name + MAZE_FILE_EXTENSION)

        meta = dict(metadata or {})
        record = {
            "created_at": str(meta.pop("created_at", datetime.now().isoformat(timespec="seconds"))),
            "algorithm": str(meta.pop("algorithm", UNKNOWN_ALGORITHM)),
            "size": [int(maze.shape[0]), int(maze.shape[1])],
            "extra": meta,
        }
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            np.save(target, maze)
            with open(self._sidecar(target), "w", encoding="utf-8") as fh:
                json.dump(record, fh, indent=2, default=str)
        except OSError as exc:
            return {"success": False, "path": None, "error": f"failed to save maze: {exc}"}
        return {"success": True, "path": str(target), "error": None}

    def load_maze(self, load_path) -> dict:
        """Load and validate a maze saved in .npy format.

        Returns:
            dict with success (bool), load_status ("loaded" or "failed"),
            maze_matrix (uint8 ndarray or None), metadata (dict or None),
            error (str or None).
        """
        failure = {
            "success": False,
            "load_status": "failed",
            "maze_matrix": None,
            "metadata": None,
        }
        try:
            source = self._resolve(load_path)
        except TypeError as exc:
            return {**failure, "error": str(exc)}
        if not source.exists():
            return {**failure, "error": f"file not found: {source}"}
        if not source.is_file():
            return {**failure, "error": f"path is not a file: {source}"}
        if source.suffix.lower() != MAZE_FILE_EXTENSION:
            return {**failure, "error": f"unsupported file format '{source.suffix}'; expected .npy"}
        try:
            raw = np.load(source, allow_pickle=False)
        except Exception as exc:
            return {**failure, "error": f"file is corrupted or unreadable: {exc}"}
        try:
            maze = to_maze_array(raw)
        except (TypeError, ValueError) as exc:
            return {**failure, "error": f"invalid maze data: {exc}"}

        return {
            "success": True,
            "load_status": "loaded",
            "maze_matrix": maze,
            "metadata": self._read_metadata(source, maze),
            "error": None,
        }

    @staticmethod
    def _sidecar(maze_file: Path) -> Path:
        return maze_file.with_name(maze_file.stem + METADATA_SUFFIX)

    def _read_metadata(self, maze_file: Path, maze: np.ndarray) -> dict:
        default = {
            "created_at": None,
            "algorithm": UNKNOWN_ALGORITHM,
            "size": [int(maze.shape[0]), int(maze.shape[1])],
            "extra": {},
        }
        sidecar = self._sidecar(maze_file)
        if not sidecar.exists():
            return default
        try:
            with open(sidecar, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return default
        if not isinstance(data, dict):
            return default
        return {
            "created_at": data.get("created_at"),
            "algorithm": data.get("algorithm", UNKNOWN_ALGORITHM),
            "size": data.get("size", default["size"]),
            "extra": data.get("extra", {}),
        }
