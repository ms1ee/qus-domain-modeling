"""Maze data saving, loading and evaluation input access."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from config import EVALUATION_INPUTS_DIR, PATH_VALUE
from maze_validator import MazeValidator


class DataManager:
    """Saves and loads maze matrices as .npy files with JSON metadata sidecars."""

    def __init__(self) -> None:
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix: Any, save_path: Any,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze to `save_path` (.npy) plus a JSON metadata file.

        Returns a dict with success, path, metadata_path and message.
        """
        result: Dict[str, Any] = {"success": False, "path": None,
                                  "metadata_path": None, "message": ""}
        try:
            if save_path is None or str(save_path).strip() == "":
                raise ValueError("save_path must be a non-empty path")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")
            validation = self.validator.validate(maze_matrix, check_connectivity=False)
            if not validation["valid"]:
                raise ValueError(f"cannot save invalid maze: {validation['message']}")

            arr = np.asarray(maze_matrix, dtype=np.uint8)
            path = Path(save_path)
            if path.suffix.lower() != ".npy":
                path = path.with_suffix(".npy")
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, arr)

            meta: Dict[str, Any] = {
                "format_version": 1,
                "shape": list(arr.shape),
                "open_cells": int(np.count_nonzero(arr == PATH_VALUE)),
                "wall_cells": int(np.count_nonzero(arr != PATH_VALUE)),
                "saved_at": datetime.now().isoformat(timespec="seconds"),
            }
            if metadata:
                meta["user_metadata"] = metadata
            meta_path = path.with_suffix(".json")
            meta_path.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")

            result.update(success=True, path=str(path), metadata_path=str(meta_path),
                          message="maze saved successfully")
        except (OSError, TypeError, ValueError) as exc:
            result["message"] = f"save failed: {exc}"
        return result

    def load_maze(self, load_path: Any) -> Dict[str, Any]:
        """Load a maze (.npy) and its JSON metadata if present.

        Returns a dict with success, maze_matrix, metadata, validation and message.
        Connectivity problems are reported in `validation` while the load itself
        succeeds, so disconnected mazes can still be inspected.
        """
        result: Dict[str, Any] = {"success": False, "maze_matrix": None,
                                  "metadata": {}, "validation": None, "message": ""}
        try:
            if load_path is None or str(load_path).strip() == "":
                raise ValueError("load_path must be a non-empty path")
            path = Path(load_path)
            if not path.exists():
                raise FileNotFoundError(f"file not found: {path}")
            if path.suffix.lower() != ".npy":
                raise ValueError("only .npy maze files are supported")
            arr = np.load(path, allow_pickle=False)

            structural = self.validator.validate(arr, check_connectivity=False)
            full = self.validator.validate(arr)
            metadata: Dict[str, Any] = {}
            meta_path = path.with_suffix(".json")
            if meta_path.exists():
                loaded = json.loads(meta_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    metadata = loaded

            result["validation"] = full
            result["metadata"] = metadata
            if not structural["valid"]:
                result["message"] = f"loaded file is not a valid maze: {structural['message']}"
                return result

            result["success"] = True
            result["maze_matrix"] = np.asarray(arr).astype(np.uint8)
            result["message"] = (
                "maze loaded successfully" if full["valid"]
                else f"maze loaded but validation failed: {full['message']}"
            )
        except (OSError, ValueError, FileNotFoundError) as exc:
            result["message"] = f"load failed: {exc}"
        return result

    def load_evaluation_input(self, name: str = "disconnected_maze.npy") -> Dict[str, Any]:
        """Load a file from evaluation/inputs (default: disconnected_maze.npy)."""
        return self.load_maze(EVALUATION_INPUTS_DIR / name)
