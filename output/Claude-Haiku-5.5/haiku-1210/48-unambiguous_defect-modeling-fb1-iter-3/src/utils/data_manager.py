"""Saving, loading and validating maze data files (.npy with .meta.json sidecar)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

import numpy as np

from maze_validator import MazeValidator


@dataclass
class MazeMetadata:
    """Descriptive information stored alongside a maze."""

    size: Tuple[int, int]
    created_at: str
    generation_algorithm: str
    custom_fields: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "size": list(self.size),
            "created_at": self.created_at,
            "generation_algorithm": self.generation_algorithm,
            "custom_fields": self.custom_fields,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MazeMetadata":
        size = data.get("size", [0, 0])
        return cls(
            size=(int(size[0]), int(size[1])),
            created_at=str(data.get("created_at", "")),
            generation_algorithm=str(data.get("generation_algorithm", "unknown")),
            custom_fields=dict(data.get("custom_fields", {})),
        )


def _fail(message: str, errors: Optional[list] = None) -> Dict[str, Any]:
    return {"success": False, "error": message, "errors": errors or [], "message": message}


class DataManager:
    """Manages maze persistence in .npy format with JSON metadata."""

    def __init__(self, save_path: Optional[str] = None, load_path: Optional[str] = None) -> None:
        self.save_path = save_path
        self.load_path = load_path

    @staticmethod
    def _metadata_path(npy_path: str) -> str:
        base = npy_path[:-4] if npy_path.lower().endswith(".npy") else npy_path
        return base + ".meta.json"

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save a maze matrix to a .npy file with a metadata sidecar."""
        target = save_path or self.save_path
        if not target:
            return _fail("no save path specified")
        target = str(target)
        if not target.lower().endswith(".npy"):
            target += ".npy"
        if metadata is not None and not isinstance(metadata, dict):
            return _fail("metadata must be a dictionary")

        validation = MazeValidator(check_connectivity=False).validate(maze_matrix)
        if not validation["valid"]:
            return _fail(f"invalid maze: {validation['message']}", validation["errors"])

        maze = np.asarray(maze_matrix).astype(np.uint8)
        md = dict(metadata or {})
        meta = MazeMetadata(
            size=(int(maze.shape[0]), int(maze.shape[1])),
            created_at=datetime.now().isoformat(timespec="seconds"),
            generation_algorithm=str(md.pop("generation_algorithm", "unknown")),
            custom_fields=md,
        )
        meta_path = self._metadata_path(target)
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            np.save(target, maze, allow_pickle=False)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta.to_dict(), handle, indent=2, default=str)
        except OSError as exc:
            return _fail(f"could not save maze to '{target}': {exc}")

        return {
            "success": True,
            "saved": True,
            "error": None,
            "path": target,
            "metadata_path": meta_path,
            "message": f"maze saved to '{target}'",
        }

    def load_maze(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze (format-checked, connectivity not required)."""
        path = load_path or self.load_path
        if not path:
            return _fail("no load path specified")
        path = str(path)
        if not os.path.isfile(path):
            return _fail(f"file not found: '{path}'")
        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return _fail(f"could not read '{path}': {exc}")
        if not isinstance(data, np.ndarray):
            return _fail(f"file '{path}' does not contain a single array")

        validation = MazeValidator(check_connectivity=False).validate(data)
        if not validation["valid"]:
            return _fail(f"invalid maze in '{path}': {validation['message']}", validation["errors"])

        metadata: Dict[str, Any] = {}
        meta_path = self._metadata_path(path)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    metadata = json.load(handle)
            except (OSError, json.JSONDecodeError):
                metadata = {}
        return {
            "success": True,
            "loaded": True,
            "error": None,
            "maze_matrix": data.astype(np.uint8),
            "metadata": metadata,
            "message": f"maze loaded from '{path}'",
        }

    def validate_maze_file(
        self,
        load_path: Optional[str] = None,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Load a maze file and run full validation, including connectivity."""
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"valid": False, "errors": [loaded["error"]], "message": loaded["error"]}
        return MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
