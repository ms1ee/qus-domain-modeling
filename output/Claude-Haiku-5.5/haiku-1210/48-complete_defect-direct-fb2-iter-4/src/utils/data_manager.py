"""Saving and loading of maze matrices (.npy) with JSON metadata sidecars."""

import json
import os
from datetime import datetime

import numpy as np

from algorithms.common import coerce_maze
from config import FORMAT_VERSION, METADATA_SUFFIX, NPY_EXTENSION, PASSAGE
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices and metadata; loads and validates them."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to ``save_path`` (.npy is appended when missing).

        Metadata is written to a sidecar JSON file ``<name>.meta.json``
        (no pickling is used).

        Returns:
            dict with keys success, path, metadata_path, metadata, error.
        """
        try:
            if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
                raise ValueError("save_path must be a non-empty string or path")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError(f"metadata must be a dict or None, got {type(metadata).__name__}")

            maze = coerce_maze(maze_matrix)
            path = os.fspath(save_path)
            if not path.lower().endswith(NPY_EXTENSION):
                path += NPY_EXTENSION
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            meta = dict(metadata or {})
            meta.update({
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "open_cells": int(np.count_nonzero(maze == PASSAGE)),
                "dtype": "uint8",
                "format_version": FORMAT_VERSION,
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            })

            with open(path, "wb") as fh:
                np.save(fh, maze, allow_pickle=False)
            meta_path = os.path.splitext(path)[0] + METADATA_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2, default=str)

            return {
                "success": True,
                "path": path,
                "metadata_path": meta_path,
                "metadata": meta,
                "error": None,
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "path": None,
                "metadata_path": None,
                "metadata": None,
                "error": str(exc),
            }

    def load_maze(self, load_path):
        """Load a maze from a .npy file and auto-parse its metadata.

        The file is checked for format and integrity (readable .npy, numeric
        0/1 values). The full maze validation result is included in the
        ``validation`` key, so disconnected mazes load successfully but are
        reported as invalid.

        Returns:
            dict with keys success, maze_matrix, metadata, validation, error.
        """
        try:
            if not isinstance(load_path, (str, os.PathLike)) or not os.fspath(load_path).strip():
                raise ValueError("load_path must be a non-empty string or path")
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(NPY_EXTENSION):
                raise ValueError(f"unsupported file format for '{path}'; expected a .npy file")
            try:
                raw = np.load(path, allow_pickle=False)
            except Exception as exc:  # numpy raises several exception types for corrupt files
                raise ValueError(f"file is not a valid or intact .npy file: {exc}") from exc

            maze = coerce_maze(raw)
            metadata = self._read_metadata(path)
            metadata.update({
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "source_dtype": str(raw.dtype),
                "source_file": path,
            })
            validation = MazeValidator().validate(maze)
            return {
                "success": True,
                "maze_matrix": maze,
                "metadata": metadata,
                "validation": validation,
                "error": None,
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "metadata": {},
                "validation": None,
                "error": str(exc),
            }

    @staticmethod
    def _read_metadata(npy_path):
        meta_path = os.path.splitext(npy_path)[0] + METADATA_SUFFIX
        if not os.path.isfile(meta_path):
            return {"metadata_file": None}
        try:
            with open(meta_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                return {"metadata_file": meta_path, "metadata_error": "metadata is not a JSON object"}
            data["metadata_file"] = meta_path
            return data
        except (OSError, json.JSONDecodeError) as exc:
            return {"metadata_file": meta_path, "metadata_error": str(exc)}
