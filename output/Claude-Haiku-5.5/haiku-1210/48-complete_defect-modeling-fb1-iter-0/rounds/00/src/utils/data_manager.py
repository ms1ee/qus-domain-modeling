"""Maze data persistence: save/load .npy files with JSON metadata sidecars."""

from __future__ import annotations

import datetime
import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

import numpy as np

from maze_validator import MazeValidator

DEFAULT_SAVE_DIRECTORY = os.path.join("data", "mazes")


@dataclass
class MazeMetadata:
    """Descriptive information stored alongside a maze."""

    size: Tuple[int, int] = (0, 0)
    algorithm: str = ""
    created_at: str = ""
    generation_time: float = 0.0
    custom_fields: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "size": list(self.size),
            "algorithm": self.algorithm,
            "created_at": self.created_at,
            "generation_time": self.generation_time,
            "custom_fields": dict(self.custom_fields),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MazeMetadata":
        size = data.get("size", (0, 0))
        return cls(
            size=tuple(size) if isinstance(size, (list, tuple)) else (0, 0),
            algorithm=str(data.get("algorithm", "")),
            created_at=str(data.get("created_at", "")),
            generation_time=float(data.get("generation_time", 0.0) or 0.0),
            custom_fields=dict(data.get("custom_fields", {}) or {}),
        )


class MazeDataManager:
    """Saves and loads maze matrices with metadata."""

    def __init__(self, save_path: str = DEFAULT_SAVE_DIRECTORY) -> None:
        self.save_path = str(save_path)
        self._validator = MazeValidator()

    def _resolve_path(self, save_path: Optional[str]) -> str:
        """Return a .npy file path for the requested save location."""
        target = self.save_path if save_path is None else os.fspath(save_path)
        if not target.lower().endswith(".npy"):
            if os.path.isdir(target) or os.path.splitext(target)[1] == "":
                stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                return os.path.join(target, f"maze_{stamp}.npy")
            target = target + ".npy"
        return target

    @staticmethod
    def _normalize_metadata(metadata: Any, shape: Tuple[int, ...]) -> Dict[str, Any]:
        if metadata is None:
            meta: Dict[str, Any] = {}
        elif isinstance(metadata, MazeMetadata):
            meta = metadata.to_dict()
        elif isinstance(metadata, dict):
            meta = dict(metadata)
        else:
            raise TypeError(f"metadata must be a dict or MazeMetadata, got {type(metadata).__name__}")
        meta.setdefault("size", list(shape))
        meta.setdefault("created_at", datetime.datetime.now().isoformat(timespec="seconds"))
        return meta

    def save(self, maze_matrix: Any, save_path: Optional[str] = None, metadata: Any = None) -> Dict[str, Any]:
        """Save a maze matrix as .npy with a .json metadata sidecar.

        Args:
            maze_matrix: Maze matrix of 0/1 values.
            save_path: Target .npy file or directory. Defaults to the manager's path.
            metadata: Optional dict or MazeMetadata.

        Returns:
            Dict with keys: success, path, metadata_path, error.
        """
        result: Dict[str, Any] = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            errors = self._validator.check_format(maze_matrix)
            if errors:
                result["error"] = "; ".join(errors)
                return result
            grid = np.asarray(maze_matrix).astype(np.uint8)
            path = self._resolve_path(save_path)
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            np.save(path, grid, allow_pickle=False)
            meta = self._normalize_metadata(metadata, grid.shape)
            meta_path = os.path.splitext(path)[0] + ".json"
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
            result.update(success=True, path=path, metadata_path=meta_path)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"failed to save maze: {exc}"
        except Exception as exc:  # defensive
            result["error"] = f"unexpected save failure: {exc}"
        return result

    def load(self, load_path: Any) -> Dict[str, Any]:
        """Load and validate a maze saved in .npy format.

        Returns:
            Dict with keys: maze_matrix (ndarray or None), status ("success" or
            "failed"), metadata (dict parsed from sidecar), valid (bool, full
            validation including connectivity), validation_errors (list), error.
        """
        result: Dict[str, Any] = {
            "maze_matrix": None,
            "status": "failed",
            "metadata": {},
            "valid": None,
            "validation_errors": [],
            "error": None,
        }
        try:
            if not isinstance(load_path, (str, os.PathLike)):
                result["error"] = f"load_path must be a string path, got {type(load_path).__name__}"
                return result
            path = os.fspath(load_path)
            if not os.path.isfile(path):
                result["error"] = f"file not found: {path}"
                return result
            if not path.lower().endswith(".npy"):
                result["error"] = "unsupported file format: only .npy files can be loaded"
                return result
            try:
                data = np.load(path, allow_pickle=False)
            except (ValueError, OSError, EOFError) as exc:
                result["error"] = f"corrupted or unreadable .npy file: {exc}"
                return result
            errors = self._validator.check_format(data)
            if errors:
                result["error"] = "invalid maze data: " + "; ".join(errors)
                return result
            grid = np.asarray(data).astype(np.uint8)

            metadata: Dict[str, Any] = {}
            meta_path = os.path.splitext(path)[0] + ".json"
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        parsed = json.load(handle)
                    if isinstance(parsed, dict):
                        metadata = parsed
                    else:
                        metadata = {"metadata_error": "metadata file is not a JSON object"}
                except (OSError, ValueError) as exc:
                    metadata = {"metadata_error": f"unreadable metadata: {exc}"}
            metadata.setdefault("size", list(grid.shape))

            validation = self._validator.validate(grid)
            result.update(
                maze_matrix=grid,
                status="success",
                metadata=metadata,
                valid=validation["valid"],
                validation_errors=validation["error_messages"],
            )
        except Exception as exc:  # defensive
            result["error"] = f"unexpected load failure: {exc}"
            result["maze_matrix"] = None
            result["status"] = "failed"
        return result
