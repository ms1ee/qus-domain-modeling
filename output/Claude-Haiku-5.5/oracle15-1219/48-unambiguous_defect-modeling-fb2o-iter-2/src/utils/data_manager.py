"""Maze persistence: .npy matrix files with .json metadata sidecars."""
from __future__ import annotations

import datetime as _dt
import json
import os
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Saves, loads and validates maze files."""

    def __init__(self, save_path: Optional[str] = None, load_path: Optional[str] = None) -> None:
        self.save_path = save_path
        self.load_path = load_path
        self._format_validator = MazeValidator(check_connectivity=False)

    @staticmethod
    def _metadata_path(npy_path: str) -> str:
        base, _ = os.path.splitext(npy_path)
        return base + ".json"

    @staticmethod
    def _fail(message: str) -> Dict[str, Any]:
        return {"success": False, "error": message}

    def save_maze(self, maze_matrix: Any, save_path: Optional[str] = None, metadata: Optional[dict] = None) -> Dict[str, Any]:
        """Save a maze to `<save_path>.npy` (adds .npy if missing) plus a .json metadata file.

        Returns dict with: success, error, path, metadata_path.
        """
        target = save_path if save_path is not None else self.save_path
        if not isinstance(target, (str, os.PathLike)) or not os.fspath(target).strip():
            return self._fail("save_path must be a non-empty string path")
        target = os.fspath(target)
        if not target.lower().endswith(".npy"):
            target += ".npy"
        if metadata is not None and not isinstance(metadata, dict):
            return self._fail("metadata must be a dict or None")

        check = self._format_validator.validate(maze_matrix)
        if not check["valid"]:
            return self._fail("invalid maze: " + "; ".join(check["errors"]))
        grid = np.asarray(maze_matrix).astype(np.uint8)

        meta_path = self._metadata_path(target)
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            np.save(target, grid, allow_pickle=False)
            payload = {
                "shape": list(grid.shape),
                "dtype": "uint8",
                "saved_at": _dt.datetime.now().isoformat(timespec="seconds"),
                "metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            return self._fail(f"failed to save maze: {exc}")
        return {"success": True, "error": None, "path": target, "metadata_path": meta_path}

    def load_maze(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze from a .npy file and its optional .json metadata.

        Returns dict with: success, error, maze_matrix (uint8 ndarray or None), metadata (dict).
        Format errors (non-numeric, wrong dimensions, values other than 0/1) fail the load.
        """
        target = load_path if load_path is not None else self.load_path
        if not isinstance(target, (str, os.PathLike)) or not os.fspath(target).strip():
            return {**self._fail("load_path must be a non-empty string path"), "maze_matrix": None, "metadata": {}}
        target = os.fspath(target)
        if not os.path.isfile(target):
            return {**self._fail(f"file not found: {target}"), "maze_matrix": None, "metadata": {}}
        if not target.lower().endswith(".npy"):
            return {**self._fail("maze files must use the .npy format"), "maze_matrix": None, "metadata": {}}
        try:
            data = np.load(target, allow_pickle=False)
        except (OSError, ValueError) as exc:
            return {**self._fail(f"failed to read maze file: {exc}"), "maze_matrix": None, "metadata": {}}

        check = self._format_validator.validate(data)
        if not check["valid"]:
            return {
                **self._fail("invalid maze file: " + "; ".join(check["errors"])),
                "maze_matrix": None,
                "metadata": {},
            }

        metadata: Dict[str, Any] = {}
        meta_path = self._metadata_path(target)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if isinstance(payload, dict) and isinstance(payload.get("metadata"), dict):
                    metadata = payload["metadata"]
            except (OSError, json.JSONDecodeError):
                metadata = {}
        return {
            "success": True,
            "error": None,
            "maze_matrix": np.asarray(data).astype(np.uint8),
            "metadata": metadata,
        }

    def load_and_validate(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze file and run full validation (including connectivity).

        Returns dict with: success, valid, errors, error, maze_matrix, metadata.
        """
        loaded = self.load_maze(load_path)
        if not loaded["success"]:
            return {
                "success": False,
                "valid": False,
                "errors": [loaded["error"]],
                "error": loaded["error"],
                "maze_matrix": None,
                "metadata": {},
            }
        validation = MazeValidator(check_connectivity=True).validate(loaded["maze_matrix"])
        return {
            "success": True,
            "valid": validation["valid"],
            "errors": validation["errors"],
            "error": None,
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
        }
