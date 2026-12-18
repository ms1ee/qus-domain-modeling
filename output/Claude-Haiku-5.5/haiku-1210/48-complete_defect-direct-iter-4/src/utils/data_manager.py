"""Saving and loading of maze matrices (.npy) with JSON metadata sidecars."""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from algorithms.common import coerce_maze
from config import OPEN, WALL
from maze_validator import MazeValidator


class DataManager:
    """Persist and restore maze data."""

    FORMAT_VERSION = 1
    META_SUFFIX = ".meta.json"

    def __init__(self):
        self.validator = MazeValidator()

    @classmethod
    def _sidecar_path(cls, path):
        return path.with_name(path.stem + cls.META_SUFFIX)

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix as .npy plus a JSON metadata sidecar.

        Args:
            maze_matrix: 2D array of 0/1 values.
            save_path: destination path; ".npy" is appended when no suffix given.
            metadata: optional JSON-serializable dict.

        Returns:
            dict with success, path, metadata_path and error.
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}

        try:
            grid = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            result["error"] = f"invalid maze matrix: {exc}"
            return result

        if metadata is not None and not isinstance(metadata, dict):
            result["error"] = "metadata must be a dictionary or None"
            return result
        try:
            user_meta = json.loads(json.dumps(metadata if metadata is not None else {}))
        except (TypeError, ValueError) as exc:
            result["error"] = f"metadata is not JSON-serializable: {exc}"
            return result

        try:
            path = Path(save_path)
            if path.suffix == "":
                path = path.with_suffix(".npy")
            elif path.suffix.lower() != ".npy":
                result["error"] = f"unsupported save format '{path.suffix}'; use .npy"
                return result
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, grid)

            sidecar = self._sidecar_path(path)
            payload = {
                "format_version": self.FORMAT_VERSION,
                "shape": [int(grid.shape[0]), int(grid.shape[1])],
                "open_cells": int((grid == OPEN).sum()),
                "wall_cells": int((grid == WALL).sum()),
                "saved_at": datetime.now(timezone.utc).isoformat(),
                "metadata": user_meta,
            }
            with open(sidecar, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result

        result.update(success=True, path=str(path), metadata_path=str(sidecar))
        return result

    def load_maze(self, load_path):
        """Load a .npy maze, check its integrity and parse its metadata.

        Returns:
            dict with success, load_status ("success" or "failed"),
            maze_matrix, metadata, validation and error.
        """
        result = {
            "success": False,
            "load_status": "failed",
            "maze_matrix": None,
            "metadata": {},
            "validation": None,
            "error": None,
        }

        try:
            path = Path(load_path)
        except TypeError:
            result["error"] = f"load_path must be a path string, got {type(load_path).__name__}"
            return result

        if not path.exists():
            result["error"] = f"file not found: {path}"
            return result
        if path.suffix.lower() != ".npy":
            result["error"] = f"unsupported file format '{path.suffix}'; expected .npy"
            return result

        try:
            raw = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"file is not a valid or readable .npy file: {exc}"
            return result
        if not isinstance(raw, np.ndarray):
            result["error"] = "file does not contain a single numpy array"
            return result

        try:
            grid = coerce_maze(raw)
        except (TypeError, ValueError) as exc:
            result["error"] = f"integrity check failed: {exc}"
            return result

        metadata = {
            "shape": [int(grid.shape[0]), int(grid.shape[1])],
            "open_cells": int((grid == OPEN).sum()),
            "wall_cells": int((grid == WALL).sum()),
            "sidecar_loaded": False,
        }
        sidecar = self._sidecar_path(path)
        if sidecar.exists():
            try:
                with open(sidecar, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if isinstance(payload, dict) and isinstance(payload.get("metadata"), dict):
                    metadata.update(payload["metadata"])
                    metadata["sidecar_loaded"] = True
                    if "saved_at" in payload:
                        metadata["saved_at"] = payload["saved_at"]
            except (OSError, ValueError) as exc:
                metadata["sidecar_error"] = str(exc)

        result.update(
            success=True,
            load_status="success",
            maze_matrix=grid,
            metadata=metadata,
            validation=self.validator.validate(grid),
        )
        return result

    def validate_file(self, load_path, start_point=None, end_point=None):
        """Load a maze file and validate it with optional start/end points."""
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"valid": False, "error": loaded["error"], "validation": None}
        validation = self.validator.validate(loaded["maze_matrix"], start_point, end_point)
        return {"valid": validation["valid"], "error": validation["error_message"] or None,
                "validation": validation}
