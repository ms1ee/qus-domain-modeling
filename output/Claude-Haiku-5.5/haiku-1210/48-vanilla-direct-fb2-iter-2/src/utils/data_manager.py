"""Maze data persistence: save and load .npy maze files with JSON metadata."""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from algorithms.common import check_maze_format
from config import DATA_EXTENSION, METADATA_SUFFIX
from maze_validator import MazeValidator


class DataManager:
    """Saves and loads maze matrices in numpy .npy format.

    Metadata is stored in a sidecar JSON file next to the .npy file
    (e.g. maze.npy -> maze.meta.json).
    """

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Returns:
            dict with success, path, metadata_path, file_size_bytes, error.
        """
        try:
            errors = check_maze_format(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            if save_path is None:
                raise ValueError("save_path must not be None")

            path = self._normalize_npy_path(save_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            maze = maze_matrix.astype(np.uint8)
            np.save(path, maze, allow_pickle=False)

            record = self._auto_metadata(maze)
            record["saved_at"] = datetime.now(timezone.utc).isoformat()
            if metadata:
                record.update(metadata)
            meta_path = self._metadata_path(path)
            meta_path.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")

            return {
                "success": True,
                "path": str(path),
                "metadata_path": str(meta_path),
                "file_size_bytes": path.stat().st_size,
                "error": None,
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "path": None,
                "metadata_path": None,
                "file_size_bytes": 0,
                "error": str(exc),
            }

    def load_maze(self, load_path):
        """Load and validate a .npy maze file.

        Returns:
            dict with success, maze_matrix, metadata, validation (MazeValidator
            result for connectivity), file_size_bytes, error.
        """
        try:
            if load_path is None:
                raise ValueError("load_path must not be None")
            path = Path(load_path)
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            if path.suffix.lower() != DATA_EXTENSION:
                raise ValueError(f"unsupported file format '{path.suffix}', expected {DATA_EXTENSION}")
            size = path.stat().st_size
            if size == 0:
                raise ValueError("file is empty")

            try:
                data = np.load(path, allow_pickle=False)
            except Exception as exc:
                raise ValueError(f"file is not a valid numpy .npy file: {exc}") from exc

            errors = check_maze_format(data)
            if errors:
                raise ValueError("invalid maze data: " + "; ".join(errors))

            maze = data.astype(np.uint8)
            metadata = self._auto_metadata(maze)
            meta_path = self._metadata_path(path)
            if meta_path.exists():
                try:
                    stored = json.loads(meta_path.read_text(encoding="utf-8"))
                    if isinstance(stored, dict):
                        metadata.update(stored)
                except (OSError, ValueError) as exc:
                    metadata["metadata_warning"] = f"could not parse metadata: {exc}"

            return {
                "success": True,
                "maze_matrix": maze,
                "metadata": metadata,
                "validation": MazeValidator().validate(maze),
                "file_size_bytes": size,
                "error": None,
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "metadata": {},
                "validation": None,
                "file_size_bytes": 0,
                "error": str(exc),
            }

    @staticmethod
    def _normalize_npy_path(save_path):
        path = Path(save_path)
        suffix = path.suffix.lower()
        if suffix == "":
            path = path.with_name(path.name + DATA_EXTENSION)
        elif suffix != DATA_EXTENSION:
            raise ValueError(f"unsupported file format '{suffix}', expected {DATA_EXTENSION}")
        return path

    @staticmethod
    def _metadata_path(path):
        path = Path(path)
        return path.with_name(path.stem + METADATA_SUFFIX)

    @staticmethod
    def _auto_metadata(maze):
        return {
            "shape": list(maze.shape),
            "dtype": str(maze.dtype),
            "open_cells": int(np.count_nonzero(maze == 0)),
            "wall_cells": int(np.count_nonzero(maze == 1)),
        }
