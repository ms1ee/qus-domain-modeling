"""Maze persistence: JSON and NumPy (.npy) save and load with validation."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

import numpy as np


class DataManager:
    """Save and load maze matrices."""

    file_format = "json"

    def save(self, maze_matrix, save_path) -> dict:
        """Save a maze matrix as JSON (default format)."""
        return self.save_json(maze_matrix, save_path)

    def save_json(self, maze_matrix, save_path) -> dict:
        """Save maze matrix values to a .json file. Metadata is not stored.

        Returns {"status", "save_path", "file_size", "error"}.
        """
        path = str(save_path) if save_path is not None else ""
        try:
            if not isinstance(maze_matrix, np.ndarray):
                raise ValueError("maze_matrix must be a numpy.ndarray")
            if maze_matrix.ndim != 2 or maze_matrix.size == 0:
                raise ValueError("maze_matrix must be a non-empty 2-D matrix")
            if not path.lower().endswith(".json"):
                raise ValueError("save_path must end with '.json'")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"maze_matrix": maze_matrix.tolist()}, handle)
            return {
                "status": "success",
                "save_path": path,
                "file_size": os.path.getsize(path),
                "error": None,
            }
        except (OSError, ValueError, TypeError) as exc:
            return {"status": "failed", "save_path": path, "file_size": 0, "error": str(exc)}

    def save_npy(self, maze_matrix, save_path) -> dict:
        """Save a maze matrix as a NumPy .npy file."""
        path = str(save_path) if save_path is not None else ""
        try:
            if not isinstance(maze_matrix, np.ndarray):
                raise ValueError("maze_matrix must be a numpy.ndarray")
            if not path.lower().endswith(".npy"):
                raise ValueError("save_path must end with '.npy'")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze_matrix, allow_pickle=False)
            return {
                "status": "success",
                "save_path": path,
                "file_size": os.path.getsize(path),
                "error": None,
            }
        except (OSError, ValueError, TypeError) as exc:
            return {"status": "failed", "save_path": path, "file_size": 0, "error": str(exc)}

    def load(self, load_path) -> dict:
        """Load a maze matrix from a .npy file with format and integrity checks.

        Returns {"status", "load_path", "maze_matrix", "error"}. Metadata is not loaded.
        """
        return self._load_npy(load_path)

    def _load_npy(self, load_path) -> dict:
        path = str(load_path) if load_path is not None else ""
        failure: Dict[str, Any] = {"status": "failed", "load_path": path, "maze_matrix": None}
        if not path.lower().endswith(".npy"):
            return {**failure, "error": "Unsupported file format: expected a .npy file"}
        if not os.path.isfile(path):
            return {**failure, "error": f"File not found: {path}"}
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return {**failure, "error": f"Corrupted or invalid .npy file: {exc}"}
        if not isinstance(data, np.ndarray):
            return {**failure, "error": "Invalid .npy content: expected a single array"}
        if data.size == 0:
            return {**failure, "error": "Invalid maze: loaded array is empty"}
        if data.ndim != 2:
            return {**failure, "error": f"Invalid maze shape {data.shape}: expected 2-D"}
        if data.dtype.kind not in "biuf":
            return {**failure, "error": f"Invalid maze dtype {data.dtype}: expected numeric"}
        return {"status": "success", "load_path": path, "maze_matrix": data, "error": None}

    def load_json(self, load_path) -> dict:
        """Load a maze matrix previously saved with save_json."""
        path = str(load_path) if load_path is not None else ""
        failure: Dict[str, Any] = {"status": "failed", "load_path": path, "maze_matrix": None}
        if not path.lower().endswith(".json"):
            return {**failure, "error": "Unsupported file format: expected a .json file"}
        if not os.path.isfile(path):
            return {**failure, "error": f"File not found: {path}"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            matrix = np.array(payload["maze_matrix"], dtype=np.uint8)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return {**failure, "error": f"Corrupted or invalid JSON maze file: {exc}"}
        if matrix.ndim != 2 or matrix.size == 0:
            return {**failure, "error": "Invalid maze shape: expected a non-empty 2-D matrix"}
        return {"status": "success", "load_path": path, "maze_matrix": matrix, "error": None}
