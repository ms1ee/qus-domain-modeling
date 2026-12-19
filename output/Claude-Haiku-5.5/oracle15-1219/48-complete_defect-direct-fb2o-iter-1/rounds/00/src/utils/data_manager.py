"""Saving and loading of maze matrices with JSON metadata."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from config import METADATA_SUFFIX, MATRIX_EXTENSION, PATH, WALL
from maze_validator import coerce_maze, count_open_components


def metadata_path_for(matrix_path: Path) -> Path:
    """Return the sidecar metadata path for a .npy file path."""
    return matrix_path.with_name(matrix_path.stem + METADATA_SUFFIX)


class DataManager:
    """Persists maze matrices as .npy files with optional .meta.json sidecars."""

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: Any,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            save_path: Destination path. A missing .npy suffix is appended.
                Parent directories are created when necessary.
            metadata: Optional dictionary stored alongside the matrix.

        Returns:
            Dictionary with success, save_path, metadata_path and error.
        """
        try:
            grid = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._failure(f"cannot save maze: {exc}")
        if save_path is None or str(save_path).strip() == "":
            return self._failure("save_path must be a non-empty path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dictionary or None")

        path = Path(save_path)
        if path.suffix.lower() != MATRIX_EXTENSION:
            path = path.with_name(path.name + MATRIX_EXTENSION)

        meta: Dict[str, Any] = dict(metadata or {})
        meta.update(
            {
                "shape": list(grid.shape),
                "dtype": str(grid.dtype),
                "open_cells": int(np.count_nonzero(grid == PATH)),
                "wall_cells": int(np.count_nonzero(grid == WALL)),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            }
        )

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, grid, allow_pickle=False)
            meta_path = metadata_path_for(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return self._failure(f"failed to write maze data: {exc}")

        return {
            "success": True,
            "save_path": str(path),
            "metadata_path": str(meta_path),
            "error": None,
        }

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load and validate a .npy maze file, parsing its metadata.

        Args:
            load_path: Path to a .npy file.

        Returns:
            Dictionary with success, status ("loaded" or "failed"), maze_matrix
            (ndarray or None), metadata (dict) and error.
        """
        if load_path is None or str(load_path).strip() == "":
            return self._failure("load_path must be a non-empty path")
        path = Path(load_path)
        if not path.is_file():
            return self._failure(f"file not found: {path}")
        if path.suffix.lower() != MATRIX_EXTENSION:
            return self._failure(f"unsupported file format '{path.suffix}'; expected a .npy file")

        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._failure(f"file is corrupted or not a valid .npy file: {exc}")

        try:
            grid = coerce_maze(data)
        except (TypeError, ValueError) as exc:
            return self._failure(f"loaded data is not a valid maze matrix: {exc}")

        metadata = self._read_metadata(path)
        metadata.update(
            {
                "source_file": str(path),
                "shape": list(grid.shape),
                "open_cells": int(np.count_nonzero(grid == PATH)),
                "wall_cells": int(np.count_nonzero(grid == WALL)),
                "is_connected": count_open_components(grid) == 1,
            }
        )
        return {
            "success": True,
            "status": "loaded",
            "maze_matrix": grid,
            "metadata": metadata,
            "error": None,
        }

    @staticmethod
    def _read_metadata(matrix_path: Path) -> Dict[str, Any]:
        meta_path = metadata_path_for(matrix_path)
        if not meta_path.is_file():
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                parsed = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "status": "failed",
            "save_path": None,
            "metadata_path": None,
            "maze_matrix": None,
            "metadata": {},
            "error": message,
        }
