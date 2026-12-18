"""Saving and loading of maze matrices with JSON metadata sidecars."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

from algorithms.common import normalize_maze


class DataManager:
    """Stores mazes as .npy files and metadata as .json sidecar files.

    Attributes:
        save_path: default save location (file or directory).
        file_format: storage format, always "npy".
    """

    file_format = "npy"

    def __init__(self, save_path: str = "data/mazes") -> None:
        self.save_path = save_path

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save a maze matrix to a .npy file with optional metadata.

        Returns:
            dict with success (bool), file_path (str or None), error (str or None).
        """
        response: Dict[str, Any] = {"success": False, "file_path": None, "error": None}
        try:
            maze = normalize_maze(maze_matrix)
            target = save_path if save_path is not None else self.save_path
            if not isinstance(target, (str, os.PathLike)) or not os.fspath(target).strip():
                raise ValueError("save_path must be a non-empty string")
            target = os.fspath(target)
            if not target.lower().endswith(".npy"):
                target += ".npy"

            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            np.save(target, maze)

            meta: Dict[str, Any] = {
                "size": list(maze.shape),
                "creation_time": datetime.now().isoformat(timespec="seconds"),
                "file_format": self.file_format,
            }
            if metadata is not None:
                if not isinstance(metadata, dict):
                    raise ValueError("metadata must be a dictionary")
                meta.update(metadata)
            sidecar = os.path.splitext(target)[0] + ".json"
            with open(sidecar, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)

            response.update(success=True, file_path=target)
        except (ValueError, OSError, TypeError) as exc:
            response["error"] = str(exc)
        return response

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a maze matrix from a .npy file and parse its metadata.

        Returns:
            dict with load_status ("success" or "error"), maze_matrix (ndarray or None),
            metadata (dict), file_path (str or None), error (str or None).
        """
        response: Dict[str, Any] = {
            "load_status": "error",
            "maze_matrix": None,
            "metadata": {},
            "file_path": None,
            "error": None,
        }
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                raise ValueError("load_path must be a string")
            path = os.fspath(load_path)
            response["file_path"] = path
            if not path.lower().endswith(".npy"):
                raise ValueError("Unsupported file format: expected a .npy file")
            if not os.path.isfile(path):
                raise ValueError(f"File not found: {path}")
            try:
                arr = np.load(path, allow_pickle=False)
            except (OSError, ValueError, EOFError) as exc:
                raise ValueError(f"Corrupted or unreadable .npy file: {exc}") from exc
            if not isinstance(arr, np.ndarray) or arr.size == 0 or arr.ndim != 2:
                raise ValueError("Loaded data is not a non-empty 2D matrix")
            if arr.dtype != bool and not np.issubdtype(arr.dtype, np.number):
                raise ValueError(f"Loaded matrix is non-numeric (dtype {arr.dtype})")

            metadata: Dict[str, Any] = {"size": list(arr.shape)}
            sidecar = os.path.splitext(path)[0] + ".json"
            if os.path.isfile(sidecar):
                try:
                    with open(sidecar, "r", encoding="utf-8") as handle:
                        stored = json.load(handle)
                    if isinstance(stored, dict):
                        metadata.update(stored)
                    else:
                        metadata["metadata_warning"] = "metadata file is not a JSON object"
                except (OSError, ValueError) as exc:
                    metadata["metadata_warning"] = f"metadata could not be parsed: {exc}"

            response.update(load_status="success", maze_matrix=arr, metadata=metadata)
        except ValueError as exc:
            response["error"] = str(exc)
        return response
