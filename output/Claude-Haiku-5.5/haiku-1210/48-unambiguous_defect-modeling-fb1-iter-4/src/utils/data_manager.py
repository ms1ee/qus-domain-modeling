"""Saving and loading of maze data (.npy with JSON metadata, or .json)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from config import Config
from maze_validator import MazeValidator

SUPPORTED_SUFFIXES = (".npy", ".json")


class DataManager:
    """Persists mazes to disk and loads them back with validation.

    .npy saves store the matrix; metadata goes to a sibling ``<stem>.meta.json``.
    .json saves store both matrix and metadata in one file.
    """

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()
        self.default_save_path: str = str(self.config.get("default_save_path", "outputs/maze.npy"))
        self.validator = MazeValidator()

    def save_maze(self, maze_matrix, save_path: str | None = None, metadata: dict | None = None) -> dict:
        """Save a maze matrix.

        Returns keys: success, file_path, metadata_path, metadata, error.
        """
        grid, errors = self.validator.check_matrix(maze_matrix)
        if errors:
            return self._error("; ".join(errors))

        path = Path(save_path or self.default_save_path)
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            path = path.with_name(path.name + ".npy")

        meta = {
            "generator_type": "unknown",
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "size": int(max(grid.shape)),
            "description": "",
            "shape": [int(grid.shape[0]), int(grid.shape[1])],
        }
        meta.update(metadata or {})

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix.lower() == ".json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump({"maze_matrix": grid.tolist(), "metadata": meta},
                              handle, indent=2, default=str)
                metadata_path = path
            else:
                np.save(path, grid)
                metadata_path = path.with_name(path.stem + ".meta.json")
                with open(metadata_path, "w", encoding="utf-8") as handle:
                    json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return self._error(f"Failed to save maze: {exc}")

        return {
            "success": True,
            "file_path": str(path),
            "metadata_path": str(metadata_path),
            "metadata": meta,
            "error": None,
        }

    def load_maze(self, load_path: str) -> dict:
        """Load and format-check a maze.

        Connectivity is not enforced here; use ``validate_maze`` for that.
        Returns keys: success, maze_matrix, metadata, error.
        """
        path = Path(load_path)
        if not path.exists():
            return self._load_error(f"File not found: {load_path}")
        suffix = path.suffix.lower()
        metadata: dict = {}
        try:
            if suffix == ".npy":
                matrix = np.load(path, allow_pickle=False)
                meta_path = path.with_name(path.stem + ".meta.json")
                if meta_path.exists():
                    with open(meta_path, "r", encoding="utf-8") as handle:
                        metadata = json.load(handle)
            elif suffix == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, dict) or "maze_matrix" not in data:
                    return self._load_error("JSON file must contain a 'maze_matrix' key")
                matrix = data["maze_matrix"]
                metadata = data.get("metadata", {}) or {}
            else:
                return self._load_error(
                    f"Unsupported file format '{suffix}'. Supported: {', '.join(SUPPORTED_SUFFIXES)}"
                )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            return self._load_error(f"Failed to read maze file: {exc}")

        grid, errors = self.validator.check_matrix(matrix)
        if errors:
            return self._load_error("; ".join(errors))
        return {"success": True, "maze_matrix": grid, "metadata": metadata, "error": None}

    def validate_maze(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze matrix (format, points and connectivity)."""
        return self.validator.validate(maze_matrix, start_point, end_point)

    def load_and_validate(self, load_path: str, start_point=None, end_point=None) -> dict:
        """Load a maze file and validate its contents in one call."""
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {"success": False, "valid": False, "maze_matrix": None,
                    "metadata": {}, "error_messages": [loaded["error"]], "error": loaded["error"]}
        report = self.validate_maze(loaded["maze_matrix"], start_point, end_point)
        return {
            "success": True,
            "valid": report["valid"],
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
            "error_messages": report["error_messages"],
            "error": None if report["valid"] else report["message"],
        }

    @staticmethod
    def _error(message: str) -> dict:
        return {"success": False, "file_path": None, "metadata_path": None,
                "metadata": {}, "error": message}

    @staticmethod
    def _load_error(message: str) -> dict:
        return {"success": False, "maze_matrix": None, "metadata": {}, "error": message}
