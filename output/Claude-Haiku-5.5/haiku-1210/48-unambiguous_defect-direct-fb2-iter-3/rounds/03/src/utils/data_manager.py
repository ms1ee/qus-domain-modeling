"""Saving, loading and validating maze data (.npy and .json formats)."""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Persist maze matrices with optional metadata."""

    def save_maze(self, maze_matrix, save_path, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze.

        A ".json" path stores the matrix and metadata in one JSON document.
        Any other path is stored as a ".npy" file (".npy" is appended when
        missing); metadata, if given, is written to a sidecar file with the
        ".meta.json" suffix.

        Args:
            maze_matrix: Maze matrix to save.
            save_path: Destination file path.
            metadata: Optional JSON-serialisable dictionary.

        Returns:
            Dict with success (bool), path (str or None), message (str).
        """
        maze, errors = MazeValidator.check_matrix(maze_matrix)
        if errors:
            return {"success": False, "path": None, "message": "; ".join(errors)}
        if metadata is not None and not isinstance(metadata, dict):
            return {"success": False, "path": None, "message": "metadata must be a dictionary"}
        if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
            return {"success": False, "path": None, "message": "save_path must be a non-empty path"}

        try:
            path = Path(save_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix.lower() == ".json":
                payload = {"maze_matrix": maze.tolist(), "metadata": metadata or {}}
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, indent=2, default=str)
            else:
                if path.suffix.lower() != ".npy":
                    path = path.with_name(path.name + ".npy")
                np.save(path, maze)
                if metadata:
                    meta_path = path.with_suffix(".meta.json")
                    with open(meta_path, "w", encoding="utf-8") as handle:
                        json.dump(metadata, handle, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            return {"success": False, "path": None, "message": f"failed to save maze: {exc}"}

        return {
            "success": True,
            "path": str(path),
            "message": f"maze of shape {maze.shape} saved successfully",
        }

    def load_maze(self, load_path) -> Dict[str, Any]:
        """Load a maze from a .npy or .json file and check its format.

        Args:
            load_path: Source file path.

        Returns:
            Dict with success (bool), maze_matrix (uint8 ndarray or None),
            metadata (dict or None) and message (str).
        """
        failure = {"success": False, "maze_matrix": None, "metadata": None}
        if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
            return {**failure, "message": "load_path must be a non-empty path"}
        path = Path(load_path)
        if not path.exists():
            return {**failure, "message": f"file not found: {path}"}

        metadata: Dict[str, Any] = {}
        try:
            if path.suffix.lower() == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    return {**failure, "message": "JSON file does not contain a 'maze_matrix' entry"}
                matrix = payload["maze_matrix"]
                metadata = payload.get("metadata") or {}
            elif path.suffix.lower() == ".npy":
                matrix = np.load(path, allow_pickle=False)
                meta_path = path.with_suffix(".meta.json")
                if meta_path.exists():
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        metadata = json.load(handle)
            else:
                return {**failure, "message": f"unsupported file format: {path.suffix or '(none)'}"}
        except (OSError, ValueError) as exc:
            return {**failure, "message": f"failed to read file {path}: {exc}"}

        maze, errors = MazeValidator.check_matrix(matrix)
        if errors:
            return {**failure, "message": "invalid maze data: " + "; ".join(errors)}
        return {
            "success": True,
            "maze_matrix": maze,
            "metadata": metadata,
            "message": f"maze of shape {maze.shape} loaded from {path}",
        }

    def validate_file(self, load_path, start_point=None, end_point=None) -> Dict[str, Any]:
        """Load a maze file and run full validation on it.

        Works for files such as evaluation/inputs/disconnected_maze.npy: a
        disconnected maze loads successfully but fails validation.

        Args:
            load_path: Path of the maze file.
            start_point: Optional [row, column] start coordinate.
            end_point: Optional [row, column] end coordinate.

        Returns:
            Validation dictionary (success, valid, errors, error_message,
            shape) plus loaded (bool).
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            message = loaded["message"]
            return {
                "success": False,
                "valid": False,
                "errors": [message],
                "error_message": message,
                "error": message,
                "message": message,
                "shape": None,
                "loaded": False,
            }
        result = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
        result["loaded"] = True
        return result
