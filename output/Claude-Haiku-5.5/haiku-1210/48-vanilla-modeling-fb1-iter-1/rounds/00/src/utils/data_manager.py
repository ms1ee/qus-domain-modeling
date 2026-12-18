"""Persistence of maze matrices and metadata in NumPy .npy format.

Saved files store a 0-d object array holding a dict with the format version,
the uint8 maze matrix and its metadata. Plain numeric .npy arrays can also
be loaded; their metadata is generated automatically.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from utils.grid import coerce_binary_maze

FORMAT_VERSION = 1
NPY_EXTENSION = ".npy"


def _parse_size(value: Any, shape: Tuple[int, ...]) -> Tuple[int, int]:
    try:
        r, c = value
        return int(r), int(c)
    except (TypeError, ValueError):
        return int(shape[0]), int(shape[1])


def _parse_point(value: Any) -> List[int]:
    if value is None:
        return []
    try:
        items = list(value)
        if len(items) == 2:
            return [int(items[0]), int(items[1])]
    except (TypeError, ValueError):
        pass
    return []


@dataclass
class MazeMetadata:
    """Descriptive information stored alongside a maze."""

    size: Tuple[int, int]
    algorithm: str = "unknown"
    start_point: List[int] = field(default_factory=list)
    end_point: List[int] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "size": [int(self.size[0]), int(self.size[1])],
            "algorithm": self.algorithm,
            "start_point": list(self.start_point),
            "end_point": list(self.end_point),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Any, shape: Tuple[int, ...]) -> "MazeMetadata":
        """Parse metadata, filling any missing fields with sensible defaults."""
        data = data if isinstance(data, dict) else {}
        size = _parse_size(data.get("size"), shape)
        algorithm = str(data.get("algorithm") or "unknown")
        created_at = str(data.get("created_at") or datetime.now().isoformat(timespec="seconds"))
        return cls(
            size=size,
            algorithm=algorithm,
            start_point=_parse_point(data.get("start_point")),
            end_point=_parse_point(data.get("end_point")),
            created_at=created_at,
        )


class DataManager:
    """Saves and loads maze matrices with metadata."""

    def __init__(self) -> None:
        self.save_path: str = ""
        self.load_path: str = ""

    def save_maze(self, maze_matrix, save_path, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze to a .npy file.

        Returns:
            dict with keys: success, file_path, file_size_bytes, error.
        """
        response: Dict[str, Any] = {
            "success": False,
            "file_path": None,
            "file_size_bytes": 0,
            "error": None,
        }
        try:
            maze = coerce_binary_maze(maze_matrix)
            path = self._resolve_save_path(save_path)
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            meta = MazeMetadata.from_dict(metadata or {}, maze.shape)

            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {
                "format_version": FORMAT_VERSION,
                "maze_matrix": maze,
                "metadata": meta.to_dict(),
            }
            np.save(path, np.array(payload, dtype=object), allow_pickle=True)

            self.save_path = path
            response.update(
                success=True,
                file_path=path,
                file_size_bytes=int(os.path.getsize(path)),
            )
        except (OSError, ValueError, TypeError) as exc:
            response["error"] = f"Failed to save maze: {exc}"
        return response

    def load_maze(self, load_path) -> Dict[str, Any]:
        """Load and validate a maze from a .npy file.

        Returns:
            dict with keys: success, maze_matrix (uint8 ndarray or None),
            metadata (dict), error.
        """
        response: Dict[str, Any] = {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "error": None,
        }
        try:
            path = os.fspath(load_path)
            if not path.lower().endswith(NPY_EXTENSION):
                raise ValueError(f"load_path must point to a .npy file, got '{path}'")
            if not os.path.isfile(path):
                raise ValueError(f"file not found: {path}")
            try:
                loaded = np.load(path, allow_pickle=True)
            except Exception as exc:
                raise ValueError(
                    f"file is not a valid .npy file or is corrupted: {exc}"
                ) from exc

            if isinstance(loaded, np.ndarray) and loaded.dtype == object and loaded.ndim == 0:
                payload = loaded.item()
                if not (isinstance(payload, dict) and "maze_matrix" in payload):
                    raise ValueError("object array in file does not contain a maze payload")
                matrix = payload["maze_matrix"]
                meta_raw = payload.get("metadata") or {}
            else:
                matrix = loaded
                meta_raw = {}

            maze = coerce_binary_maze(matrix)
            metadata = MazeMetadata.from_dict(meta_raw, maze.shape).to_dict()
            self.load_path = path
            response.update(success=True, maze_matrix=maze, metadata=metadata)
        except (OSError, ValueError, TypeError) as exc:
            response["error"] = f"Failed to load maze: {exc}"
        return response

    @staticmethod
    def _resolve_save_path(save_path) -> str:
        path = os.fspath(save_path)
        if not path.strip():
            raise ValueError("save_path must not be empty")
        root, ext = os.path.splitext(path)
        if ext == "":
            path = path + NPY_EXTENSION
        elif ext.lower() != NPY_EXTENSION:
            raise ValueError(f"save_path must use the .npy extension, got '{ext}'")
        return path
