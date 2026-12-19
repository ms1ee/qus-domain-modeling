"""Saving and loading maze data in .json and .npy formats."""

import json
from pathlib import Path
from typing import Any, Dict, Union

import numpy as np

from algorithms.common import check_maze_matrix
from config import DISCONNECTED_MAZE_RELPATH, PROJECT_ROOT
from maze_validator import MazeValidator


class DataManager:
    """Persist maze matrices and load them back with validation."""

    def save_maze(self, maze_matrix, save_path: Union[str, Path]) -> Dict[str, Any]:
        """Save a maze to .json or .npy. Metadata is not saved."""
        result: Dict[str, Any] = {
            "success": False,
            "save_path": None,
            "file_size_bytes": 0,
            "error": None,
        }
        try:
            maze = check_maze_matrix(maze_matrix)
            path = Path(save_path)
            suffix = path.suffix.lower()
            if suffix not in (".json", ".npy"):
                raise ValueError("save path must end with .json or .npy")
            path.parent.mkdir(parents=True, exist_ok=True)
            if suffix == ".json":
                payload = {"maze_matrix": maze.astype(int).tolist()}
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
            else:
                with open(path, "wb") as handle:
                    np.save(handle, maze)
            result.update(
                success=True,
                save_path=str(path),
                file_size_bytes=path.stat().st_size,
            )
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path: Union[str, Path]) -> Dict[str, Any]:
        """Load and validate a maze from .npy (or .json). Metadata is not loaded."""
        result: Dict[str, Any] = {"success": False, "maze_matrix": None, "error": None}
        try:
            path = self._resolve(load_path)
            suffix = path.suffix.lower()
            if suffix == ".npy":
                maze = self._load_npy(path)
            elif suffix == ".json":
                maze = self._load_json(path)
            else:
                raise ValueError(f"unsupported file format '{suffix}'; use .npy or .json")

            report = MazeValidator().validate(maze)
            if not report["valid"]:
                raise ValueError(f"loaded data is not a valid maze: {report['error_message']}")
            if suffix == ".json":
                maze = maze.astype(np.uint8)
            result.update(success=True, maze_matrix=maze)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def load_disconnected_maze(self) -> Dict[str, Any]:
        """Load evaluation/inputs/disconnected_maze.npy (used for connectivity tests)."""
        return self.load_maze(DISCONNECTED_MAZE_RELPATH)

    @staticmethod
    def _resolve(load_path) -> Path:
        path = Path(load_path)
        if not path.is_absolute() and not path.exists():
            candidate = PROJECT_ROOT / path
            if candidate.exists():
                path = candidate
        if not path.exists():
            raise FileNotFoundError(f"file not found: {load_path}")
        if not path.is_file():
            raise ValueError(f"path is not a file: {load_path}")
        return path

    @staticmethod
    def _load_npy(path: Path) -> np.ndarray:
        try:
            data = np.load(path, allow_pickle=False)
        except Exception as exc:  # corrupted or non-numpy content
            raise ValueError(f"corrupted or invalid .npy file: {exc}")
        if not isinstance(data, np.ndarray):
            raise ValueError(".npy file must contain a single numpy array")
        return data

    @staticmethod
    def _load_json(path: Path) -> np.ndarray:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            if "maze_matrix" not in data:
                raise ValueError("JSON file must contain a 'maze_matrix' key")
            data = data["maze_matrix"]
        try:
            return np.array(data)
        except ValueError as exc:
            raise ValueError(f"invalid maze data in JSON: {exc}")
