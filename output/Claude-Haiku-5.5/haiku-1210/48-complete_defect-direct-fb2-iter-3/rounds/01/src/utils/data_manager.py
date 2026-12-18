"""Saving and loading of maze matrices with JSON metadata sidecars."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from config import METADATA_EXTENSION, MAZE_EXTENSION
from maze_validator import MazeValidator


def _json_default(obj: Any) -> Any:
    """Convert numpy and other objects into JSON-serialisable values."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, Path):
        return str(obj)
    return str(obj)


class DataManager:
    """Save and load maze matrices as ``.npy`` files with ``.json`` metadata."""

    def __init__(self) -> None:
        self._validator = MazeValidator()

    def save_maze(self, maze_matrix: Any, save_path: Any,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix and its metadata.

        The matrix is written to ``save_path`` (the ``.npy`` extension is added
        when missing). Metadata is written to a ``.json`` file with the same
        base name.

        Args:
            maze_matrix: Maze matrix to save (0 open, 1 wall).
            save_path: Destination file path.
            metadata: Optional JSON-serialisable dictionary.

        Returns:
            Dictionary with ``success``, ``error``, ``path`` and ``metadata_path``.
        """
        matrix, errors = self._validator.check_matrix(maze_matrix)
        if errors:
            return self._failure("invalid maze matrix: " + "; ".join(errors))
        if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
            return self._failure("save_path must be a non-empty string or path")
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dictionary or None")

        path = Path(save_path)
        if path.suffix.lower() != MAZE_EXTENSION:
            path = Path(str(path) + MAZE_EXTENSION)
        meta_path = path.with_suffix(METADATA_EXTENSION)

        record = {
            "format": "maze-npy",
            "version": 1,
            "shape": list(matrix.shape),
            "dtype": str(matrix.dtype),
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "metadata": metadata or {},
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, matrix)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, default=_json_default)
        except (OSError, TypeError, ValueError) as exc:
            return self._failure(f"failed to save maze: {exc}")
        return {
            "success": True,
            "error": None,
            "path": str(path),
            "metadata_path": str(meta_path),
        }

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load and validate a maze saved in ``.npy`` format.

        Returns:
            Dictionary with ``success``, ``error``, ``load_status`` (``"loaded"``
            or a failure description), ``maze_matrix`` (uint8 ndarray or None)
            and ``metadata`` (shape, dtype, file size and any stored metadata).
        """
        if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
            return self._failure("load_path must be a non-empty string or path")
        path = Path(load_path)
        if not path.exists():
            return self._failure(f"file not found: {path}", status="file not found")
        if not path.is_file():
            return self._failure(f"path is not a file: {path}", status="not a file")
        if path.suffix.lower() != MAZE_EXTENSION:
            return self._failure(
                f"unsupported file format '{path.suffix}'; expected {MAZE_EXTENSION}",
                status="unsupported format",
            )
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._failure(
                f"file is corrupted or not a valid .npy file: {exc}",
                status="corrupted file",
            )
        if not isinstance(data, np.ndarray):
            return self._failure("file does not contain a single array", status="invalid content")

        matrix, errors = self._validator.check_matrix(data)
        if errors:
            return self._failure(
                "maze integrity check failed: " + "; ".join(errors),
                status="integrity check failed",
            )

        metadata: Dict[str, Any] = {
            "shape": list(matrix.shape),
            "dtype": str(data.dtype),
            "file_size_bytes": os.path.getsize(path),
        }
        meta_path = path.with_suffix(METADATA_EXTENSION)
        if meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    metadata["saved_at"] = stored.get("saved_at")
                    metadata["stored_metadata"] = stored.get("metadata", {})
                else:
                    metadata["sidecar_warning"] = "metadata file does not contain an object"
            except (OSError, json.JSONDecodeError) as exc:
                metadata["sidecar_warning"] = f"metadata file unreadable: {exc}"

        return {
            "success": True,
            "error": None,
            "load_status": "loaded",
            "maze_matrix": matrix,
            "metadata": metadata,
        }

    @staticmethod
    def _failure(message: str, status: str = "failed") -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "load_status": status,
            "maze_matrix": None,
            "metadata": {},
            "path": None,
            "metadata_path": None,
        }
