"""Maze persistence: save and load .npy matrices with JSON metadata sidecars."""

import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

import numpy as np

from maze_validator import MazeValidator


class DataManager:
    """Saves and loads maze matrices.

    A saved maze ``name.npy`` gets a metadata sidecar ``name.json`` holding
    size, algorithm, created_at and extra fields.
    """

    def __init__(self, save_path: Optional[str] = None,
                 load_path: Optional[str] = None) -> None:
        self.save_path = save_path
        self.load_path = load_path

    @staticmethod
    def build_metadata(size: Optional[int] = None, algorithm: str = "unknown",
                       extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Create a MazeMetadata-style dictionary."""
        return {
            "size": size,
            "algorithm": algorithm,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "extra": dict(extra) if extra else {},
        }

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {"success": False, "error": message}

    @staticmethod
    def _metadata_path(npy_path: str) -> str:
        return os.path.splitext(npy_path)[0] + ".json"

    def save_maze(self, maze_matrix: Any, save_path: Optional[str] = None,
                  metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Save a maze matrix to .npy with optional metadata.

        Returns keys: success, path, metadata_path, metadata, error.
        """
        target = save_path if save_path is not None else self.save_path
        if not isinstance(target, str) or not target.strip():
            return self._failure("save_path must be a non-empty string")
        if metadata is not None and not isinstance(metadata, dict):
            return self._failure("metadata must be a dict or None")

        maze, errors = MazeValidator().check_matrix(maze_matrix)
        if errors:
            return self._failure("invalid maze matrix: " + "; ".join(errors))

        if not target.lower().endswith(".npy"):
            target = target + ".npy"

        meta = self.build_metadata(size=int(maze.shape[0]))
        if metadata:
            for key in ("size", "algorithm", "created_at"):
                if key in metadata:
                    meta[key] = metadata[key]
            extra = dict(meta["extra"])
            if isinstance(metadata.get("extra"), dict):
                extra.update(metadata["extra"])
            for key, value in metadata.items():
                if key not in ("size", "algorithm", "created_at", "extra"):
                    extra[key] = value
            meta["extra"] = extra

        meta_path = self._metadata_path(target)
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            np.save(target, maze)
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            return self._failure(f"failed to save maze: {exc}")

        return {
            "success": True,
            "path": target,
            "metadata_path": meta_path,
            "metadata": meta,
            "error": None,
        }

    def load_maze(self, load_path: Optional[str] = None) -> Dict[str, Any]:
        """Load a maze from a .npy file and parse its metadata.

        The matrix format is checked; connectivity and other semantic checks
        are reported in the ``validation`` entry.

        Returns keys: success, maze_matrix, metadata, validation, load_status, error.
        """
        target = load_path if load_path is not None else self.load_path
        if not isinstance(target, str) or not target.strip():
            return self._failure_load("load_path must be a non-empty string")
        if not os.path.isfile(target):
            return self._failure_load(f"file not found: {target}")
        if not target.lower().endswith(".npy"):
            return self._failure_load("unsupported file format; expected a .npy file")

        try:
            data = np.load(target, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return self._failure_load(f"file is corrupted or unreadable: {exc}")

        if not isinstance(data, np.ndarray):
            return self._failure_load("file does not contain a numpy array")
        maze, errors = MazeValidator().check_matrix(data)
        if errors:
            return self._failure_load("invalid maze data: " + "; ".join(errors))

        metadata = self.build_metadata(size=int(maze.shape[0]))
        meta_path = self._metadata_path(target)
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    for key in ("size", "algorithm", "created_at"):
                        if key in stored:
                            metadata[key] = stored[key]
                    if isinstance(stored.get("extra"), dict):
                        metadata["extra"] = stored["extra"]
            except (OSError, json.JSONDecodeError):
                metadata["extra"]["metadata_warning"] = "metadata sidecar could not be parsed"

        validation = MazeValidator().validate(maze)
        return {
            "success": True,
            "maze_matrix": maze,
            "metadata": metadata,
            "validation": validation,
            "load_status": "loaded",
            "error": None,
        }

    @staticmethod
    def _failure_load(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "maze_matrix": None,
            "metadata": None,
            "validation": None,
            "load_status": "failed",
            "error": message,
        }
