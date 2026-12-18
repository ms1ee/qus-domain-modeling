"""Maze persistence: saving and loading .npy maze files with JSON metadata."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

import config
from maze_validator import MazeValidator


@dataclass
class MazeMetadata:
    """Descriptive information stored alongside a maze file."""

    algorithm: str = "unknown"
    size: int = 0
    created_at: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MazeMetadata":
        return cls(
            algorithm=str(data.get("algorithm", "unknown")),
            size=int(data.get("size", 0) or 0),
            created_at=str(data.get("created_at", "")),
            extra=dict(data.get("extra", {}) or {}),
        )


class DataManager:
    """Saves and loads maze matrices.

    Mazes are stored as .npy files; the metadata is stored in a sidecar
    .json file with the same base name.

    Attributes:
        default_save_directory: Directory used when no save path is given.
    """

    def __init__(self, default_save_directory: Optional[str] = None) -> None:
        self.default_save_directory = default_save_directory or config.DEFAULT_SAVE_DIRECTORY

    def save(self, maze_matrix: Any, save_path: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix and its metadata.

        Args:
            maze_matrix: Maze matrix to save (must be a valid 0/1 2-D matrix).
            save_path: Target .npy path; defaults to a timestamped file in the
                default save directory.
            metadata: Optional dict with keys algorithm, size, extra.

        Returns:
            Dictionary with success, path, metadata_path and error.
        """
        result: Dict[str, Any] = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            grid, errors = MazeValidator().check_format(maze_matrix)
            if grid is None:
                raise ValueError("invalid maze: " + "; ".join(errors))
            meta = self._normalize_metadata(metadata, grid)
            path = self._resolve_save_path(save_path)
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            np.save(path, grid, allow_pickle=False)
            meta_path = self._metadata_path(path)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta.to_dict(), handle, indent=2, default=str)
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result
        result.update({"success": True, "path": path, "metadata_path": meta_path})
        return result

    def load(self, load_path: str) -> Dict[str, Any]:
        """Load a maze matrix and metadata from a .npy file.

        Only the format is checked here; use validate_file for full validation.

        Returns:
            Dictionary with success, maze_matrix, metadata and error.
        """
        result: Dict[str, Any] = {"success": False, "maze_matrix": None, "metadata": None, "error": None}
        try:
            path = self._check_load_path(load_path)
            arr = np.load(path, allow_pickle=False)
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = f"failed to load maze: {exc}"
            return result
        grid, errors = MazeValidator().check_format(arr)
        if grid is None:
            result["error"] = "invalid maze file: " + "; ".join(errors)
            return result
        result.update({"success": True, "maze_matrix": grid, "metadata": self._read_metadata(path)})
        return result

    def validate_file(self, load_path: str) -> Dict[str, Any]:
        """Load a maze file and run full validation (format and connectivity).

        Returns:
            Dictionary with success, valid, errors, error, maze_matrix and metadata.
        """
        loaded = self.load(load_path)
        if not loaded["success"]:
            return {
                "success": False,
                "valid": False,
                "errors": [loaded["error"]],
                "error": loaded["error"],
                "maze_matrix": None,
                "metadata": None,
            }
        report = MazeValidator().validate(loaded["maze_matrix"])
        return {
            "success": True,
            "valid": report["valid"],
            "errors": report["errors"],
            "error": None,
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
        }

    def _normalize_metadata(self, metadata: Any, grid: np.ndarray) -> MazeMetadata:
        if metadata is None:
            return MazeMetadata(size=int(grid.shape[0]), created_at=self._timestamp())
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be a dictionary or None")
        extra = metadata.get("extra", {})
        if not isinstance(extra, dict):
            raise ValueError("metadata['extra'] must be a dictionary")
        extra = dict(extra)
        for key, value in metadata.items():
            if key not in ("algorithm", "size", "created_at", "extra"):
                extra[key] = value
        size = metadata.get("size", int(grid.shape[0]))
        return MazeMetadata(
            algorithm=str(metadata.get("algorithm", "unknown")),
            size=int(size),
            created_at=self._timestamp(),
            extra=extra,
        )

    def _resolve_save_path(self, save_path: Any) -> str:
        if save_path is None:
            name = f"maze_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.npy"
            return os.path.join(self.default_save_directory, name)
        if not isinstance(save_path, (str, os.PathLike)):
            raise TypeError("save_path must be a string path")
        path = os.fspath(save_path)
        if not path.lower().endswith(".npy"):
            path += ".npy"
        return path

    @staticmethod
    def _check_load_path(load_path: Any) -> str:
        if not isinstance(load_path, (str, os.PathLike)):
            raise TypeError("load_path must be a string path")
        path = os.fspath(load_path)
        if not path.lower().endswith(".npy"):
            raise ValueError(f"unsupported file format for {path!r}; expected a .npy file")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"file not found: {path}")
        return path

    @staticmethod
    def _metadata_path(path: str) -> str:
        return os.path.splitext(path)[0] + ".json"

    def _read_metadata(self, path: str) -> Dict[str, Any]:
        meta_path = self._metadata_path(path)
        if not os.path.isfile(meta_path):
            return {}
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _timestamp() -> str:
        return datetime.now().isoformat(timespec="seconds")
