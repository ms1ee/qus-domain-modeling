"""Maze data persistence: save/load .npy matrices with JSON metadata."""
from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any, Dict, Optional, Union

import numpy as np

from utils.grid import OPEN, WALL, analyze_matrix


class DataManager:
    """Saves and loads maze matrices in numpy (.npy) format with metadata."""

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: Union[str, Path],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Save a maze matrix to a .npy file with a JSON metadata sidecar.

        Returns:
            Dictionary with success, error, path and metadata_path.
        """
        result: Dict[str, Any] = {"success": False, "error": None, "path": None, "metadata_path": None}
        try:
            maze = analyze_matrix(maze_matrix)
            if save_path is None or not str(save_path).strip():
                raise ValueError("save_path must be a non-empty path")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            path = Path(save_path)
            if path.suffix.lower() != ".npy":
                path = path.with_name(path.name + ".npy")
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze)
            meta = {
                "shape": list(maze.shape),
                "saved_at": datetime.datetime.now().isoformat(),
                "metadata": metadata or {},
            }
            meta_path = path.with_suffix(".json")
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
            result.update(success=True, path=str(path), metadata_path=str(meta_path))
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path: Union[str, Path]) -> Dict[str, Any]:
        """Load and validate a .npy maze file, auto-parsing metadata.

        Returns:
            Dictionary with success, error, maze_matrix (uint8 ndarray or None)
            and metadata (dict or None).
        """
        result: Dict[str, Any] = {"success": False, "error": None, "maze_matrix": None, "metadata": None}
        try:
            if load_path is None:
                raise ValueError("load_path must not be None")
            path = Path(load_path)
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            if path.suffix.lower() != ".npy":
                raise ValueError(f"unsupported file format '{path.suffix}'; expected .npy")
            try:
                raw = np.load(path, allow_pickle=False)
            except (ValueError, OSError, EOFError) as exc:
                raise ValueError(f"file is not a valid .npy file or is corrupted: {exc}") from exc
            maze = analyze_matrix(raw)
            metadata: Dict[str, Any] = {
                "shape": list(maze.shape),
                "open_cells": int(np.count_nonzero(maze == OPEN)),
                "wall_cells": int(np.count_nonzero(maze == WALL)),
                "file": str(path),
            }
            meta_path = path.with_suffix(".json")
            if meta_path.exists():
                try:
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        saved = json.load(handle)
                    if isinstance(saved, dict):
                        metadata["saved_metadata"] = saved.get("metadata", {})
                        metadata["saved_at"] = saved.get("saved_at")
                except (OSError, ValueError):
                    metadata["saved_metadata"] = {"warning": "metadata sidecar could not be parsed"}
            result.update(success=True, maze_matrix=maze, metadata=metadata)
        except (OSError, ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result
