"""Maze persistence: .npy matrices with JSON metadata sidecar files."""

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from config import PATH, WALL
from maze_validator import matrix_errors, to_binary_matrix


class DataManager:
    """Saves and loads maze matrices together with metadata."""

    @staticmethod
    def _resolve_save_path(save_path):
        if save_path is None or str(save_path).strip() == "":
            raise ValueError("save path must be a non-empty string")
        path = Path(save_path)
        if path.suffix.lower() != ".npy":
            path = path.with_suffix(".npy")
        return path

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix to <name>.npy and metadata to <name>.json.

        Args:
            maze_matrix: 2-D array of 0/1 values.
            save_path: target path; the .npy suffix is enforced.
            metadata: optional dict stored alongside the matrix.

        Returns:
            dict with success, error, path and metadata_path.
        """
        result = {"success": False, "error": None, "path": None, "metadata_path": None}
        try:
            matrix = to_binary_matrix(maze_matrix)
            path = self._resolve_save_path(save_path)
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, matrix, allow_pickle=False)

            meta_path = path.with_suffix(".json")
            payload = {
                "format": "maze-npy",
                "version": 1,
                "shape": list(matrix.shape),
                "wall_cells": int(np.count_nonzero(matrix == WALL)),
                "path_cells": int(np.count_nonzero(matrix == PATH)),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
                "metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, default=str)

            result.update(success=True, path=str(path), metadata_path=str(meta_path))
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result

    @staticmethod
    def _read_metadata(path, matrix):
        metadata = {"shape": list(matrix.shape), "source": str(path)}
        meta_path = path.with_suffix(".json")
        if meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if isinstance(payload, dict):
                    metadata.update(payload)
            except (OSError, json.JSONDecodeError):
                metadata["metadata_warning"] = "metadata file could not be parsed"
        return metadata

    def load_maze(self, load_path):
        """Load and validate a .npy maze file.

        Returns:
            dict with success (bool), status ("loaded" or "failed"), error,
            maze_matrix (uint8 ndarray or None) and metadata (dict).
        """
        result = {
            "success": False,
            "status": "failed",
            "error": None,
            "maze_matrix": None,
            "metadata": {},
        }
        try:
            if load_path is None or str(load_path).strip() == "":
                raise ValueError("load path must be a non-empty string")
            path = Path(load_path)
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            if path.suffix.lower() != ".npy":
                raise ValueError(f"unsupported file format '{path.suffix}'; expected .npy")
            try:
                matrix = np.load(path, allow_pickle=False)
            except Exception as exc:  # corrupted or non-numpy content
                raise ValueError(
                    f"file is corrupted or not a valid numpy file: {exc}"
                ) from exc
            errors = matrix_errors(matrix)
            if errors:
                raise ValueError("invalid maze data: " + "; ".join(errors))
            matrix = matrix.astype(np.uint8)
            result.update(
                success=True,
                status="loaded",
                maze_matrix=matrix,
                metadata=self._read_metadata(path, matrix),
            )
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result
