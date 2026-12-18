"""Maze persistence: save/load .npy matrices with JSON metadata sidecars.

Each maze saved to `name.npy` has its metadata stored in `name.json` next to it.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from config import DEFAULT_DATA_DIR, MAZE_FILE_SUFFIX, METADATA_FILE_SUFFIX
from maze_validator import MazeValidator


class DataManager:
    """Save and load maze matrices with metadata.

    Attributes:
        save_path: Default directory used when no explicit path is given.
    """

    def __init__(self, save_path=None) -> None:
        self.save_path = str(save_path if save_path is not None else DEFAULT_DATA_DIR)
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path, metadata: Optional[Dict[str, Any]] = None) -> Dict:
        """Save a maze matrix to a .npy file with a JSON metadata sidecar.

        Args:
            maze_matrix: 2D maze matrix (0/1 values).
            save_path: Target file path. A missing ".npy" suffix is added.
            metadata: Optional dictionary merged into the stored metadata.

        Returns:
            dict with success (bool), path, metadata_path and error (str or None).
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}

        validation = self.validator.validate(maze_matrix, check_connectivity=False)
        if not validation["valid"]:
            result["error"] = "Invalid maze matrix: " + "; ".join(validation["error_messages"])
            return result

        if metadata is not None and not isinstance(metadata, dict):
            result["error"] = "metadata must be a dictionary or None"
            return result

        if save_path is None:
            result["error"] = "save_path must be provided"
            return result

        try:
            target = Path(save_path)
        except TypeError:
            result["error"] = f"save_path must be a path string, got {type(save_path).__name__}"
            return result

        if target.suffix == "":
            target = target.with_suffix(MAZE_FILE_SUFFIX)
        if target.suffix.lower() != MAZE_FILE_SUFFIX:
            result["error"] = f"Unsupported save format '{target.suffix}'; use {MAZE_FILE_SUFFIX}"
            return result
        if target.is_dir():
            result["error"] = f"save_path {target} is a directory, not a file"
            return result

        grid = np.asarray(maze_matrix).astype(np.uint8)
        meta = self._build_metadata(grid, metadata)
        meta_path = target.with_suffix(METADATA_FILE_SUFFIX)

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            np.save(target, grid, allow_pickle=False)
        except OSError as exc:
            result["error"] = f"Could not write maze file {target}: {exc}"
            return result

        try:
            meta_path.write_text(
                json.dumps(meta, indent=2, default=_json_default), encoding="utf-8"
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"Could not write metadata file {meta_path}: {exc}"
            return result

        result.update(success=True, path=str(target), metadata_path=str(meta_path))
        return result

    def load_maze(self, load_path) -> Dict:
        """Load and validate a maze stored as .npy.

        Returns:
            dict with keys:
                success (bool), status (str: "loaded" or "failed"),
                maze_matrix (numpy.ndarray uint8 or None),
                metadata (dict or None), warning (str or None), error (str or None).
        """
        result = {
            "success": False,
            "status": "failed",
            "maze_matrix": None,
            "metadata": None,
            "warning": None,
            "error": None,
        }

        if load_path is None:
            result["error"] = "load_path must be provided"
            return result
        try:
            path = Path(load_path)
        except TypeError:
            result["error"] = f"load_path must be a path string, got {type(load_path).__name__}"
            return result

        if not path.exists():
            result["error"] = f"File not found: {path}"
            return result
        if path.is_dir():
            result["error"] = f"load_path {path} is a directory, not a file"
            return result
        if path.suffix.lower() != MAZE_FILE_SUFFIX:
            result["error"] = f"Unsupported file format '{path.suffix}'; expected {MAZE_FILE_SUFFIX}"
            return result

        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:
            result["error"] = f"File is not a valid .npy file or is corrupted: {exc}"
            return result

        if not isinstance(data, np.ndarray):
            result["error"] = "File does not contain a single numpy array"
            return result

        validation = self.validator.validate(data, check_connectivity=False)
        if not validation["valid"]:
            result["error"] = "Integrity check failed: " + "; ".join(validation["error_messages"])
            return result

        maze = data.astype(np.uint8)
        metadata, warning = self._load_metadata(path, maze)

        result.update(
            success=True,
            status="loaded",
            maze_matrix=maze,
            metadata=metadata,
            warning=warning,
        )
        return result

    def _build_metadata(self, grid: np.ndarray, metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        meta = {
            "size": [int(grid.shape[0]), int(grid.shape[1])],
            "algorithm": "unknown",
            "generation_time": 0.0,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        if metadata:
            meta.update(metadata)
        meta["size"] = [int(grid.shape[0]), int(grid.shape[1])]
        return meta

    def _load_metadata(self, path: Path, maze: np.ndarray):
        """Parse the JSON sidecar if present; otherwise derive basic metadata."""
        fallback = {
            "size": [int(maze.shape[0]), int(maze.shape[1])],
            "algorithm": "unknown",
            "generation_time": 0.0,
            "created_at": None,
        }
        meta_path = path.with_suffix(METADATA_FILE_SUFFIX)
        if not meta_path.exists():
            return fallback, "No metadata file found; basic metadata derived from the maze"
        try:
            parsed = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return fallback, f"Metadata file could not be parsed: {exc}"
        if not isinstance(parsed, dict):
            return fallback, "Metadata file does not contain a JSON object"

        merged = dict(fallback)
        merged.update(parsed)
        merged["size"] = [int(maze.shape[0]), int(maze.shape[1])]
        return merged, None


def _json_default(obj):
    """JSON serializer for numpy and other non-standard types."""
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)
