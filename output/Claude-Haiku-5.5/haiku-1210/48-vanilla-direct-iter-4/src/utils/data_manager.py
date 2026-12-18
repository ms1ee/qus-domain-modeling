"""Maze data persistence in numpy (.npy) format with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from algorithms.grid_utils import check_maze_matrix
from maze_validator import MazeValidator

METADATA_SUFFIX = ".meta.json"


class DataManager:
    """Saves and loads maze matrices together with metadata.

    Metadata is stored in a sidecar file named like the maze with the suffix
    ".meta.json" (e.g. maze.npy -> maze.meta.json). Loading automatically parses
    the sidecar when present.
    """

    def __init__(self, validator=None):
        self.validator = validator or MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to a .npy file.

        Args:
            maze_matrix: maze matrix (0/1 integer values, 2D).
            save_path: destination path; ".npy" is appended if missing.
            metadata: optional dict stored alongside the maze.

        Returns:
            dict: success (bool), save_path (str), metadata_path (str),
                  file_size_bytes (int), error (str or None).
        """
        try:
            check_maze_matrix(maze_matrix)
            if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
                raise ValueError("save_path must be a non-empty string")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")

            path = os.fspath(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)

            data = maze_matrix.astype(np.uint8)
            np.save(path, data)

            meta = dict(metadata or {})
            meta.update(
                {
                    "shape": list(data.shape),
                    "dtype": "uint8",
                    "open_cells": int(np.count_nonzero(data == 0)),
                    "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                }
            )
            metadata_path = path[:-4] + METADATA_SUFFIX
            with open(metadata_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            return {
                "success": True,
                "save_path": path,
                "metadata_path": metadata_path,
                "file_size_bytes": os.path.getsize(path),
                "error": None,
            }
        except Exception as exc:
            return {
                "success": False,
                "save_path": None,
                "metadata_path": None,
                "file_size_bytes": 0,
                "error": str(exc),
            }

    def load_maze(self, load_path):
        """Load a maze from a .npy file and validate its format and integrity.

        Args:
            load_path: path to a .npy file.

        Returns:
            dict: success (bool), maze_matrix (numpy.ndarray or None),
                  metadata (dict), validation (dict or None),
                  load_path (str or None), error (str or None).
        """
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                raise TypeError("load_path must be a string path")
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            if not path.lower().endswith(".npy"):
                raise ValueError("unsupported file format; expected a .npy file")
            try:
                data = np.load(path, allow_pickle=False)
            except Exception as exc:
                raise ValueError(
                    f"file is not a valid numpy .npy file or is corrupted: {exc}"
                ) from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array")

            metadata = {"shape": list(data.shape), "dtype": str(data.dtype)}
            metadata_path = path[:-4] + METADATA_SUFFIX
            if os.path.isfile(metadata_path):
                with open(metadata_path, "r", encoding="utf-8") as handle:
                    try:
                        stored = json.load(handle)
                    except json.JSONDecodeError as exc:
                        raise ValueError(f"metadata file is not valid JSON: {exc}") from exc
                if not isinstance(stored, dict):
                    raise ValueError("metadata file must contain a JSON object")
                metadata.update(stored)

            validation = self.validator.validate(data)
            return {
                "success": True,
                "maze_matrix": data,
                "metadata": metadata,
                "validation": validation,
                "load_path": path,
                "error": None,
            }
        except Exception as exc:
            return {
                "success": False,
                "maze_matrix": None,
                "metadata": {},
                "validation": None,
                "load_path": None,
                "error": str(exc),
            }
