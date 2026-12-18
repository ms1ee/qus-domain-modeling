"""Saving and loading of maze matrices (JSON save, NPY load)."""
from __future__ import annotations

import json
import os
from typing import Any, Dict

import numpy as np


class DataManager:
    """Persists maze matrices. Metadata is not saved or loaded."""

    def __init__(self, save_path: str = None, load_path: str = None) -> None:
        self.save_path = save_path
        self.load_path = load_path

    def save_maze(self, maze_matrix: Any, save_path: str) -> Dict[str, Any]:
        """Save the matrix as a .json file.

        Returns save_status ("success" or "failed"), file_size in bytes and error.
        """
        try:
            if not isinstance(maze_matrix, np.ndarray):
                raise ValueError("maze_matrix must be a numpy.ndarray")
            if maze_matrix.size == 0:
                raise ValueError("cannot save an empty maze matrix")
            if not isinstance(save_path, str) or not save_path.strip():
                raise ValueError("save_path must be a non-empty string")
            if not save_path.lower().endswith(".json"):
                raise ValueError("save_path must have a .json extension")
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": maze_matrix.tolist()}
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            self.save_path = save_path
            return {
                "save_status": "success",
                "file_size": int(os.path.getsize(save_path)),
                "save_path": save_path,
                "error": None,
            }
        except (ValueError, OSError, TypeError) as exc:
            return {
                "save_status": "failed",
                "file_size": 0,
                "save_path": save_path,
                "error": str(exc),
            }

    def load_json(self, load_path: str) -> Dict[str, Any]:
        """Load a matrix previously written by save_maze."""
        try:
            if not isinstance(load_path, str) or not load_path.lower().endswith(".json"):
                raise ValueError("load_path must be a .json file")
            if not os.path.isfile(load_path):
                raise ValueError(f"file not found: {load_path}")
            with open(load_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                raise ValueError("JSON file does not contain a 'maze_matrix' entry")
            matrix = np.asarray(payload["maze_matrix"], dtype=np.uint8)
            if matrix.ndim != 2 or matrix.size == 0:
                raise ValueError("loaded maze_matrix must be a non-empty 2-D array")
            return {"load_status": "success", "maze_matrix": matrix, "error": None}
        except (ValueError, OSError, json.JSONDecodeError, TypeError) as exc:
            return {"load_status": "failed", "maze_matrix": None, "error": str(exc)}

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a .npy maze matrix and validate its format and integrity.

        Returns load_status, maze_matrix and error. Metadata is not loaded.
        """
        try:
            if not isinstance(load_path, str) or not load_path.strip():
                raise ValueError("load_path must be a non-empty string")
            if not load_path.lower().endswith(".npy"):
                raise ValueError("load_path must have a .npy extension")
            if not os.path.isfile(load_path):
                raise ValueError(f"file not found: {load_path}")
            try:
                matrix = np.load(load_path, allow_pickle=False)
            except (ValueError, OSError, EOFError) as exc:
                raise ValueError(f"file is not a valid or intact .npy file: {exc}") from exc
            if not isinstance(matrix, np.ndarray):
                raise ValueError("file does not contain a single numpy array")
            if matrix.ndim != 2 or matrix.size == 0:
                raise ValueError(
                    f"maze matrix must be a non-empty 2-D array, got shape {matrix.shape}"
                )
            if not np.issubdtype(matrix.dtype, np.integer):
                raise ValueError(f"maze matrix must have an integer dtype, got {matrix.dtype}")
            self.load_path = load_path
            return {"load_status": "success", "maze_matrix": matrix, "error": None}
        except ValueError as exc:
            return {"load_status": "failed", "maze_matrix": None, "error": str(exc)}
