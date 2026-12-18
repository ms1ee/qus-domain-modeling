"""Saving (.json) and loading (.npy) maze matrices."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Union

import numpy as np

from algorithms.grid_utils import find_non_binary_values, to_maze_array, validate_binary_matrix


class DataManager:
    """Manages maze files. Metadata is not stored or loaded."""

    supported_save_format = ".json"
    supported_load_format = ".npy"

    def save_maze(self, maze_matrix: Any, save_path: Union[str, os.PathLike]) -> Dict[str, Any]:
        """Save a maze matrix as JSON.

        Returns:
            Dict with success, file_path, file_size and error.
        """
        try:
            arr = to_maze_array(maze_matrix)
            validate_binary_matrix(arr)
            path = self._resolve_path(save_path, self.supported_save_format)
        except (TypeError, ValueError) as exc:
            return self._save_failure(str(exc))

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"maze_matrix": arr.astype(np.int64).tolist()}
            with path.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            file_size = path.stat().st_size
        except OSError as exc:
            return self._save_failure(f"could not write file: {exc}")

        return {"success": True, "file_path": str(path), "file_size": int(file_size), "error": None}

    def load_maze(self, load_path: Union[str, os.PathLike]) -> Dict[str, Any]:
        """Load and validate a .npy maze file.

        Returns:
            Dict with success, maze_matrix (or None) and error. Metadata is not loaded.
        """
        try:
            path = self._resolve_path(load_path, self.supported_load_format)
        except (TypeError, ValueError) as exc:
            return self._load_failure(str(exc))
        if not path.exists():
            return self._load_failure(f"file not found: {path}")
        if not path.is_file():
            return self._load_failure(f"path is not a file: {path}")

        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._load_failure(f"invalid or corrupted .npy file: {exc}")

        if not isinstance(data, np.ndarray):
            return self._load_failure("invalid file content: expected a single numpy array")
        if not (np.issubdtype(data.dtype, np.integer) or data.dtype == np.bool_):
            return self._load_failure(f"incorrect data type {data.dtype}: expected integer values")
        if data.ndim != 2:
            return self._load_failure(f"incorrect shape {data.shape}: maze matrix must be 2-D")
        if data.size == 0:
            return self._load_failure("maze matrix is empty")
        invalid = find_non_binary_values(data)
        if invalid:
            return self._load_failure(f"maze matrix contains values other than 0 and 1: {invalid[:5]}")

        return {"success": True, "maze_matrix": data, "error": None}

    @staticmethod
    def _resolve_path(value: Any, extension: str) -> Path:
        if not isinstance(value, (str, os.PathLike)):
            raise TypeError("file path must be a string or path-like object")
        path = Path(value)
        if path.suffix.lower() != extension:
            raise ValueError(f"unsupported file extension '{path.suffix}'; expected '{extension}'")
        return path

    @staticmethod
    def _save_failure(message: str) -> Dict[str, Any]:
        return {"success": False, "file_path": None, "file_size": 0, "error": message}

    @staticmethod
    def _load_failure(message: str) -> Dict[str, Any]:
        return {"success": False, "maze_matrix": None, "error": message}
