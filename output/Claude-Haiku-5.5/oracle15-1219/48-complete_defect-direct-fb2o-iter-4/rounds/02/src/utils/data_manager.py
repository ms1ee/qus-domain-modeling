"""Saving and loading of maze matrices with metadata (.npy + .json)."""

import json
from pathlib import Path

import numpy as np

from algorithms.common import coerce_maze
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices as .npy files with JSON metadata sidecars."""

    def __init__(self):
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to a .npy file.

        Metadata (if given) is written next to it as a .json file with the
        same stem. Derived statistics (shape, open/wall counts) are added.

        Args:
            maze_matrix: 2-D 0/1 maze matrix.
            save_path: target path; the suffix must be .npy (added if missing).
            metadata: optional JSON-serializable dict.

        Returns:
            dict with keys success, path, metadata_path, error.
        """
        arr, errors = coerce_maze(maze_matrix)
        if errors:
            return {"success": False, "path": None, "metadata_path": None,
                    "error": "invalid maze_matrix: " + "; ".join(errors)}
        if metadata is not None and not isinstance(metadata, dict):
            return {"success": False, "path": None, "metadata_path": None,
                    "error": "metadata must be a dict or None"}

        path = Path(save_path)
        if path.suffix == "":
            path = path.with_suffix(".npy")
        if path.suffix.lower() != ".npy":
            return {"success": False, "path": None, "metadata_path": None,
                    "error": f"unsupported save format '{path.suffix}'; use .npy"}

        maze_uint8 = arr.astype(np.uint8)
        meta = dict(metadata or {})
        meta.update({
            "shape": [int(maze_uint8.shape[0]), int(maze_uint8.shape[1])],
            "open_cells": int(np.count_nonzero(maze_uint8 == 0)),
            "wall_cells": int(np.count_nonzero(maze_uint8 == 1)),
            "dtype": "uint8",
        })
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze_uint8)
            meta_path = path.with_suffix(".json")
            with meta_path.open("w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except (OSError, ValueError) as exc:
            return {"success": False, "path": None, "metadata_path": None,
                    "error": f"could not save maze to '{path}': {exc}"}
        return {"success": True, "path": str(path),
                "metadata_path": str(meta_path), "error": None}

    def load_maze(self, load_path):
        """Load and validate a maze stored in .npy format.

        Metadata is parsed from the .json sidecar when present and always
        includes derived shape and cell counts.

        Returns:
            dict with keys success, maze_matrix (ndarray or None), metadata
            (dict), error (None or message).
        """
        failure = {"success": False, "maze_matrix": None, "metadata": {}}
        path = Path(load_path)
        if not path.exists():
            return {**failure, "error": f"file not found: '{path}'"}
        if path.suffix.lower() != ".npy":
            return {**failure, "error": f"unsupported file format '{path.suffix}'; expected .npy"}
        try:
            arr = np.load(path, allow_pickle=False)
        except Exception as exc:  # corrupted or non-.npy content
            return {**failure, "error": f"file is corrupted or not a valid .npy file: {exc}"}

        report = self.validator.validate(arr)
        if not report["valid"]:
            return {**failure, "error": "invalid maze data: " + report["message"]}

        metadata = {}
        meta_path = path.with_suffix(".json")
        if meta_path.exists():
            try:
                with meta_path.open("r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    metadata.update(loaded)
            except (OSError, json.JSONDecodeError):
                metadata["metadata_warning"] = f"could not parse metadata file '{meta_path}'"
        metadata.update({
            "shape": [int(arr.shape[0]), int(arr.shape[1])],
            "open_cells": int(np.count_nonzero(arr == 0)),
            "wall_cells": int(np.count_nonzero(arr == 1)),
        })
        return {"success": True, "maze_matrix": arr.astype(np.uint8),
                "metadata": metadata, "error": None}
