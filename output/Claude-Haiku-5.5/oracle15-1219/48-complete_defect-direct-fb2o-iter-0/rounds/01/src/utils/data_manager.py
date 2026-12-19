"""Saving and loading of maze matrices with JSON metadata sidecar files.

Mazes are stored as ``.npy`` (numpy binary). Metadata is stored in a sidecar
``.json`` file with the same base name.
"""

import datetime
import json
from pathlib import Path

import numpy as np

from algorithms.common import check_binary_grid
from config import DATA_FORMAT_VERSION, PASSABLE, WALL
from maze_validator import MazeValidator


class DataManager:
    """Persists and restores maze matrices and their metadata."""

    def __init__(self):
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to ``.npy`` with a ``.json`` metadata sidecar.

        Args:
            maze_matrix: 2D matrix with values 0/1.
            save_path: Target path; ``.npy`` is appended if the suffix differs.
            metadata: Optional dict of extra metadata merged into the saved metadata.

        Returns:
            dict: success (bool), path, metadata_path, metadata, error (str or None).
        """
        try:
            if save_path is None or not str(save_path).strip():
                raise ValueError("save path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dictionary or None")
            grid = check_binary_grid(maze_matrix)

            path = Path(save_path)
            if path.suffix.lower() != ".npy":
                path = path.with_name(path.name + ".npy")
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(str(path), grid)

            meta = self._build_metadata(grid)
            meta["saved_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            if metadata:
                meta.update({str(key): value for key, value in metadata.items()})
            meta_path = path.with_suffix(".json")
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            return {
                "success": True,
                "path": str(path),
                "metadata_path": str(meta_path),
                "metadata": meta,
                "error": None,
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "path": None,
                "metadata_path": None,
                "metadata": None,
                "error": f"failed to save maze: {exc}",
            }

    def load_maze(self, load_path):
        """Load and validate a ``.npy`` maze, parsing its metadata.

        Connectivity problems do not make loading fail; they are reported in
        ``metadata["validation"]``.

        Args:
            load_path: Path to a ``.npy`` file.

        Returns:
            dict: success (bool), status ("loaded" or "failed"), maze_matrix
            (numpy.ndarray or None), metadata (dict or None), error (str or None).
        """
        def failure(message):
            return {
                "success": False,
                "status": "failed",
                "maze_matrix": None,
                "metadata": None,
                "error": message,
            }

        if load_path is None or not str(load_path).strip():
            return failure("load path must be a non-empty string")
        path = Path(load_path)
        if not path.exists():
            return failure(f"file not found: {path}")
        if not path.is_file():
            return failure(f"path is not a file: {path}")
        if path.suffix.lower() != ".npy":
            return failure(f"unsupported file format '{path.suffix}'; expected .npy")
        try:
            data = np.load(str(path), allow_pickle=False)
        except Exception as exc:  # noqa: BLE001 - corrupted files raise various errors
            return failure(f"corrupted or unreadable .npy file: {exc}")
        if not isinstance(data, np.ndarray):
            return failure("file does not contain a numpy array")
        try:
            grid = check_binary_grid(data)
        except (TypeError, ValueError) as exc:
            return failure(f"invalid maze data in file: {exc}")

        meta = self._build_metadata(grid)
        sidecar = self._read_sidecar(path)
        if sidecar:
            meta.update(sidecar)
        report = self._validator.validate(grid)
        meta["validation"] = {"valid": report["valid"], "errors": report["errors"]}
        return {
            "success": True,
            "status": "loaded",
            "maze_matrix": grid,
            "metadata": meta,
            "error": None,
        }

    @staticmethod
    def _build_metadata(grid):
        total = int(grid.size)
        walls = int(np.count_nonzero(grid == WALL))
        return {
            "format_version": DATA_FORMAT_VERSION,
            "shape": [int(grid.shape[0]), int(grid.shape[1])],
            "total_cells": total,
            "wall_count": walls,
            "open_count": int(np.count_nonzero(grid == PASSABLE)),
        }

    @staticmethod
    def _read_sidecar(path):
        meta_path = path.with_suffix(".json")
        if not meta_path.is_file():
            return None
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, ValueError):
            return None
        return loaded if isinstance(loaded, dict) else None
