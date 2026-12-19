"""Saving and loading of maze matrices with JSON metadata sidecars."""
import json
import os
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from algorithms.common import MazeInputError, validate_grid
from config import DEFAULT_DATA_DIR, METADATA_SUFFIX


@dataclass
class LoadStatus:
    """Result of a load operation."""

    success: bool
    message: str
    metadata: dict = field(default_factory=dict)


class DataManager:
    """Persist mazes as .npy files with metadata stored alongside them.

    Metadata is written to ``<name>.meta.json`` next to ``<name>.npy`` and
    contains ``created_at``, ``algorithm``, ``shape``, ``dtype`` and
    ``custom_fields``.
    """

    def __init__(self, base_path=DEFAULT_DATA_DIR, file_format="npy"):
        self.base_path = os.path.abspath(base_path)
        self.file_format = file_format

    def _resolve(self, path):
        if not isinstance(path, (str, os.PathLike)):
            raise MazeInputError(f"path must be a string, got {type(path).__name__}")
        resolved = os.fspath(path)
        if not resolved:
            raise MazeInputError("path must not be empty")
        if not os.path.isabs(resolved):
            resolved = os.path.join(self.base_path, resolved)
        return resolved

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: 2-D 0/1 maze.
            save_path: Target path; relative paths are resolved against ``base_path``.
            metadata: Optional dict. The key ``algorithm`` is stored as the
                algorithm name; all other keys go into ``custom_fields``.

        Returns:
            dict: ``success``, ``path``, ``metadata_path`` and ``message``.
        """
        try:
            grid = validate_grid(maze_matrix)
            if metadata is not None and not isinstance(metadata, dict):
                raise MazeInputError("metadata must be a dict or None")
            path = self._resolve(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            np.save(path, grid, allow_pickle=False)

            user_fields = dict(metadata or {})
            algorithm = str(user_fields.pop("algorithm", "unknown"))
            meta = {
                "algorithm": algorithm,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "shape": list(grid.shape),
                "dtype": str(grid.dtype),
                "custom_fields": user_fields,
            }
            meta_path = path[: -len(".npy")] + METADATA_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
            return {
                "success": True,
                "path": path,
                "metadata_path": meta_path,
                "message": "maze saved successfully",
            }
        except (OSError, ValueError, TypeError) as exc:
            return {
                "success": False,
                "path": None,
                "metadata_path": None,
                "message": f"save failed: {exc}",
            }

    def load_maze(self, load_path):
        """Load and validate a maze stored in .npy format.

        Args:
            load_path: Path to the .npy file (relative paths resolve against ``base_path``).

        Returns:
            tuple: ``(maze_matrix, load_status)`` where ``maze_matrix`` is a uint8
            ndarray on success or None on failure, and ``load_status`` is a
            :class:`LoadStatus` with ``success``, ``message`` and ``metadata``.
        """
        try:
            path = self._resolve(load_path)
        except MazeInputError as exc:
            return None, LoadStatus(False, str(exc))
        if not os.path.isfile(path):
            return None, LoadStatus(False, f"file not found: {path}")
        if not path.lower().endswith(".npy"):
            return None, LoadStatus(False, "unsupported file format; only .npy is supported")
        try:
            raw = np.load(path, allow_pickle=False)
        except Exception as exc:  # noqa: BLE001 - any read failure means a bad file
            return None, LoadStatus(False, f"file is corrupted or not a valid .npy file: {exc}")
        if not isinstance(raw, np.ndarray):
            return None, LoadStatus(False, "file does not contain a single array")
        try:
            grid = validate_grid(raw)
        except MazeInputError as exc:
            return None, LoadStatus(False, f"integrity check failed: {exc}")

        metadata = self._read_metadata(path)
        metadata.setdefault("shape", list(grid.shape))
        metadata.setdefault("dtype", str(grid.dtype))
        return grid, LoadStatus(True, "maze loaded and validated successfully", metadata)

    @staticmethod
    def _read_metadata(npy_path):
        meta_path = npy_path[: -len(".npy")] + METADATA_SUFFIX
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}
