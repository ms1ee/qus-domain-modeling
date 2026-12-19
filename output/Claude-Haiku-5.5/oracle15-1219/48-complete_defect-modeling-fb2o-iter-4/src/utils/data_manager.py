"""Saving and loading of maze matrices with JSON metadata sidecar files."""

import json
import os
from datetime import datetime

import numpy as np

from algorithms.common import validate_grid
from maze_validator import MazeValidator

METADATA_SUFFIX = ".meta.json"


class DataManager:
    """Manages .npy maze files and their metadata.

    Metadata is stored next to the matrix in a ``<name>.meta.json`` file,
    which keeps the .npy file loadable without pickle support.
    """

    def __init__(self, save_path="data/mazes"):
        self.save_path = save_path
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path=None, metadata=None):
        """Save a maze matrix and optional metadata.

        Args:
            maze_matrix: maze matrix to store (0 open, 1 wall).
            save_path: destination .npy path (".npy" is appended if missing);
                       defaults to <self.save_path>/maze.npy.
            metadata: optional JSON-serialisable dict.

        Returns:
            dict with success (bool), file_path, metadata_path and error.
        """
        result = {"success": False, "file_path": None, "metadata_path": None, "error": None}
        try:
            target = save_path if save_path is not None else os.path.join(self.save_path, "maze.npy")
            if not isinstance(target, str):
                raise TypeError("save_path must be a string")
            if not target.lower().endswith(".npy"):
                target += ".npy"
            grid = validate_grid(maze_matrix)

            meta = {
                "shape": list(grid.shape),
                "size": int(grid.shape[0]),
                "open_cells": int(np.count_nonzero(grid == 0)),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
                "format": "npy",
            }
            if metadata is not None:
                if not isinstance(metadata, dict):
                    raise TypeError("metadata must be a dict")
                meta.update(metadata)

            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            np.save(target, grid)
            meta_path = target[: -len(".npy")] + METADATA_SUFFIX
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            result.update(success=True, file_path=target, metadata_path=meta_path)
        except Exception as exc:  # noqa: BLE001 - report every failure gracefully
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a .npy maze file, validate it and parse its metadata.

        Returns:
            dict with maze_matrix (or None), load_status ("success"/"failed"),
            metadata (dict), validation (validator result or None),
            file_path and error (None or message).
        """
        result = {
            "maze_matrix": None,
            "load_status": "failed",
            "metadata": {},
            "validation": None,
            "file_path": load_path,
            "error": None,
        }
        try:
            if not isinstance(load_path, str):
                raise TypeError("load_path must be a string")
            if not load_path.lower().endswith(".npy"):
                raise ValueError(f"unsupported file format for '{load_path}'; expected .npy")
            if not os.path.isfile(load_path):
                raise FileNotFoundError(f"file not found: {load_path}")

            array = np.load(load_path, allow_pickle=False)
            if not isinstance(array, np.ndarray):
                raise ValueError("file does not contain a numpy array")
            grid = validate_grid(array)
            validation = self.validator.validate(grid)

            metadata = {"shape": list(grid.shape), "size": int(grid.shape[0])}
            meta_path = load_path[: -len(".npy")] + METADATA_SUFFIX
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        stored = json.load(handle)
                    if isinstance(stored, dict):
                        metadata.update(stored)
                    else:
                        metadata["metadata_warning"] = "metadata file is not a JSON object"
                except (OSError, ValueError) as exc:
                    metadata["metadata_warning"] = f"could not parse metadata: {exc}"

            result.update(
                maze_matrix=grid,
                load_status="success",
                metadata=metadata,
                validation=validation,
            )
        except Exception as exc:  # noqa: BLE001 - never crash on bad files
            result["error"] = f"failed to load maze: {exc}"
        return result
