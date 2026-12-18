"""Maze persistence in .npy and .json formats with validation on load.

The JSON format stores the matrix together with the dtype and shape needed to
reconstruct it. No other metadata (timing, start/end points) is stored.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Save, load and validate maze files."""

    supported_formats = [".npy", ".json"]

    def __init__(self) -> None:
        self.validator = MazeValidator()

    # ------------------------------------------------------------------
    def save_maze(self, maze_matrix: Any, save_path: Any) -> Dict[str, Any]:
        """Save a maze matrix to ``.json`` or ``.npy``.

        Returns:
            dict with ``success``, ``saved``, ``file_path``, ``file_format``,
            ``file_size`` (bytes) and ``error``.
        """
        try:
            path = self._prepare_path(save_path)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        validation = self.validator.validate(maze_matrix)
        if not validation["valid"]:
            return self._failure(
                "cannot save invalid maze: " + "; ".join(validation["error_messages"])
            )

        matrix = np.asarray(maze_matrix)
        fmt = path.suffix.lower()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if fmt == ".npy":
                np.save(str(path), matrix)
            else:
                payload = {
                    "format": "maze-json",
                    "version": 1,
                    "dtype": str(matrix.dtype),
                    "shape": list(matrix.shape),
                    "maze_matrix": matrix.tolist(),
                }
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
            file_size = os.path.getsize(path)
        except OSError as exc:
            return self._failure(f"failed to write {path}: {exc}")

        return {
            "success": True,
            "saved": True,
            "file_path": str(path),
            "file_format": fmt.lstrip("."),
            "file_size": int(file_size),
            "error": None,
        }

    # ------------------------------------------------------------------
    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze from ``.npy`` or ``.json`` and validate its format.

        Metadata is not loaded. Returns:
            dict with ``success``, ``maze_matrix``, ``load_status``
            ("loaded" or "failed"), ``file_format``, ``file_size`` and ``error``.
        """
        try:
            path = self._prepare_path(load_path)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), status="failed")
        if not path.is_file():
            return self._failure(f"file not found: {path}", status="failed")

        fmt = path.suffix.lower()
        try:
            if fmt == ".npy":
                matrix = np.load(str(path), allow_pickle=False)
            else:
                matrix = self._load_json(path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return self._failure(f"failed to read {path}: {exc}", status="failed")

        validation = self.validator.validate(matrix)
        if not validation["valid"]:
            return self._failure(
                "invalid maze file: " + "; ".join(validation["error_messages"]),
                status="invalid",
            )

        return {
            "success": True,
            "maze_matrix": matrix,
            "load_status": "loaded",
            "file_format": fmt.lstrip("."),
            "file_size": int(os.path.getsize(path)),
            "error": None,
        }

    def load_and_validate(
        self, load_path: Any, start_point: Any = None, end_point: Any = None
    ) -> Dict[str, Any]:
        """Load a maze file and run full validation including connectivity."""
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            loaded["validation"] = {"valid": False, "error_messages": [loaded["error"]]}
            return loaded
        validation = self.validator.validate(
            loaded["maze_matrix"], start_point, end_point
        )
        loaded["validation"] = validation
        loaded["success"] = bool(validation["valid"])
        loaded["error"] = validation["error"]
        return loaded

    # ------------------------------------------------------------------
    def _prepare_path(self, file_path: Any) -> Path:
        if not isinstance(file_path, (str, os.PathLike)):
            raise TypeError("file path must be a string or path-like object")
        path = Path(file_path)
        if path.suffix.lower() not in self.supported_formats:
            raise ValueError(
                f"unsupported file format {path.suffix!r}; supported: "
                + ", ".join(self.supported_formats)
            )
        return path

    @staticmethod
    def _load_json(path: Path) -> np.ndarray:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict) or "maze_matrix" not in data:
            raise ValueError("JSON file must contain a 'maze_matrix' entry")
        dtype = data.get("dtype", "uint8")
        matrix = np.array(data["maze_matrix"], dtype=dtype)
        shape = data.get("shape")
        if shape is not None and list(matrix.shape) != list(shape):
            raise ValueError(
                f"stored shape {shape} does not match matrix shape {list(matrix.shape)}"
            )
        return matrix

    @staticmethod
    def _failure(message: str, status: str = "failed") -> Dict[str, Any]:
        return {
            "success": False,
            "saved": False,
            "maze_matrix": None,
            "load_status": status,
            "file_path": None,
            "file_format": None,
            "file_size": 0,
            "error": message,
        }
