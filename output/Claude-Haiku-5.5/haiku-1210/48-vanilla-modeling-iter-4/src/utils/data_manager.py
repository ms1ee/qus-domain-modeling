"""Saving and loading mazes in numpy (.npy) format with metadata."""
from __future__ import annotations

import os
import pickle
from datetime import datetime
from typing import Any, Dict, Optional, Union

import numpy as np

from config import MAZE_FILE_EXTENSION, MAZE_FILE_FORMAT_TAG
from maze import MazeMetadata
from maze_validator import MazeValidator


class MazeDataManager:
    """Persist maze matrices and their metadata as .npy files."""

    def __init__(self, validator: Optional[MazeValidator] = None) -> None:
        self.validator = validator or MazeValidator()
        self.save_path: Optional[str] = None
        self.load_path: Optional[str] = None

    @staticmethod
    def _check_path(path: Any) -> str:
        if not isinstance(path, str) or not path:
            raise ValueError("path must be a non-empty string")
        if not path.lower().endswith(MAZE_FILE_EXTENSION):
            raise ValueError(f"maze files must use the {MAZE_FILE_EXTENSION} extension: {path}")
        return path

    @staticmethod
    def _build_metadata(maze: np.ndarray, metadata: Union[None, Dict[str, Any], MazeMetadata]) -> Dict[str, Any]:
        if metadata is None:
            base: Dict[str, Any] = {}
        elif isinstance(metadata, MazeMetadata):
            base = metadata.to_dict()
        elif isinstance(metadata, dict):
            base = dict(metadata)
        else:
            raise TypeError("metadata must be a dict, a MazeMetadata or None")
        parsed = MazeMetadata.from_dict(base, default_size=maze.shape)
        return parsed.to_dict()

    def save_maze(
        self,
        maze_matrix: Any,
        save_path: str,
        metadata: Union[None, Dict[str, Any], MazeMetadata] = None,
    ) -> Dict[str, Any]:
        """Save a maze and its metadata to a .npy file.

        Returns:
            dict with keys: success, save_status ("saved" or "failed"),
            file_path, file_size (bytes), metadata, error.
        """
        result: Dict[str, Any] = {
            "success": False,
            "save_status": "failed",
            "file_path": None,
            "file_size": 0,
            "metadata": None,
            "error": None,
        }
        try:
            path = self._check_path(save_path)
            errors = self.validator.check_format(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            maze = np.array(maze_matrix, copy=True)
            meta = self._build_metadata(maze, metadata)
            payload = np.empty((), dtype=object)
            payload[()] = {
                "format": MAZE_FILE_FORMAT_TAG,
                "maze_matrix": maze,
                "metadata": meta,
            }
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "wb") as handle:
                np.save(handle, payload, allow_pickle=True)
            size = os.path.getsize(path)
            self.save_path = path
            result.update(
                success=True,
                save_status="saved",
                file_path=path,
                file_size=int(size),
                metadata=meta,
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path: str) -> Dict[str, Any]:
        """Load a maze from a .npy file, parsing metadata and validating the format.

        Plain numpy arrays are accepted; metadata is then derived from the shape.
        Connectivity problems are reported in the 'validation' entry without
        failing the load.

        Returns:
            dict with keys: success, load_status ("loaded" or "failed"),
            maze_matrix, metadata, validation, error.
        """
        result: Dict[str, Any] = {
            "success": False,
            "load_status": "failed",
            "maze_matrix": None,
            "metadata": None,
            "validation": None,
            "error": None,
        }
        try:
            path = self._check_path(load_path)
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file not found: {path}")
            try:
                with open(path, "rb") as handle:
                    data = np.load(handle, allow_pickle=True)
            except (OSError, ValueError, EOFError, pickle.UnpicklingError) as exc:
                raise ValueError(f"file is corrupted or unreadable: {exc}") from exc

            if isinstance(data, np.ndarray) and data.dtype == object and data.shape == ():
                payload = data.item()
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    raise ValueError("unrecognized object payload in maze file")
                maze = payload["maze_matrix"]
                raw_meta = payload.get("metadata") or {}
            elif isinstance(data, np.ndarray):
                maze = data
                raw_meta = {}
            else:
                raise ValueError("file does not contain a numpy array")

            errors = self.validator.check_format(maze)
            if errors:
                raise ValueError("invalid maze file: " + "; ".join(errors))

            meta = MazeMetadata.from_dict(dict(raw_meta), default_size=maze.shape).to_dict()
            validation = self.validator.validate(maze)
            self.load_path = path
            result.update(
                success=True,
                load_status="loaded",
                maze_matrix=maze,
                metadata=meta,
                validation=validation,
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
