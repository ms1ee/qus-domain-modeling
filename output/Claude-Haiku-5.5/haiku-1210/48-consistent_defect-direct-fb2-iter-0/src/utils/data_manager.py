"""Saving and loading maze data (.json and .npy)."""

import json
from pathlib import Path

import numpy as np

from config import JSON_EXTENSION, NPY_EXTENSION
from maze_validator import MazeValidator


class DataManager:
    """Persists maze matrices. Metadata is not stored or loaded."""

    def __init__(self):
        self._validator = MazeValidator()

    # ----- saving -------------------------------------------------------
    def save_maze_json(self, maze_matrix, save_path):
        """Save the maze matrix as JSON. Returns status, path, file_size_bytes, error."""
        return self._save(maze_matrix, save_path, JSON_EXTENSION)

    def save_maze_npy(self, maze_matrix, save_path):
        """Save the maze matrix in numpy binary format."""
        return self._save(maze_matrix, save_path, NPY_EXTENSION)

    def _save(self, maze_matrix, save_path, extension):
        result = {"success": False, "path": None, "file_size_bytes": 0, "message": "", "error": None}
        try:
            errors = self._validator.check_structure(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            path = self._resolve_path(save_path, extension)
            if extension == JSON_EXTENSION:
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump({"maze_matrix": maze_matrix.tolist()}, handle)
            else:
                np.save(path, maze_matrix)
            size = path.stat().st_size
            result.update(
                success=True,
                path=str(path),
                file_size_bytes=int(size),
                message=f"Saved maze to {path} ({size} bytes)",
            )
        except (ValueError, OSError, TypeError) as exc:
            result["error"] = f"Failed to save maze: {exc}"
        return result

    # ----- loading ------------------------------------------------------
    def load_maze_npy(self, load_path):
        """Load a maze from a .npy file. Returns success, maze_matrix, message, error."""
        result = {"success": False, "maze_matrix": None, "message": "", "error": None}
        try:
            path = self._existing_path(load_path, NPY_EXTENSION)
            try:
                data = np.load(path, allow_pickle=False)
            except Exception as exc:  # noqa: BLE001 - any failure means an unreadable file
                raise ValueError(f"file is not a valid .npy file or is corrupted: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array")
            if data.ndim != 2 or data.size == 0:
                raise ValueError(f"loaded data has invalid shape {data.shape}; expected a non-empty 2D array")
            result.update(
                success=True,
                maze_matrix=data,
                message=f"Loaded maze of shape {data.shape} from {path}",
            )
        except (ValueError, OSError, TypeError) as exc:
            result["error"] = f"Failed to load maze: {exc}"
        return result

    def load_maze_json(self, load_path):
        """Load a maze from a .json file written by save_maze_json."""
        result = {"success": False, "maze_matrix": None, "message": "", "error": None}
        try:
            path = self._existing_path(load_path, JSON_EXTENSION)
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"file is not valid JSON: {exc}") from exc
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                raise ValueError("JSON file does not contain a 'maze_matrix' entry")
            data = np.array(payload["maze_matrix"])
            if data.ndim != 2 or data.size == 0:
                raise ValueError(f"loaded data has invalid shape {data.shape}")
            result.update(success=True, maze_matrix=data, message=f"Loaded maze from {path}")
        except (ValueError, OSError, TypeError) as exc:
            result["error"] = f"Failed to load maze: {exc}"
        return result

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a .npy maze and validate it (e.g. evaluation/inputs/disconnected_maze.npy)."""
        loaded = self.load_maze_npy(load_path)
        if not loaded["success"]:
            return {"success": False, "valid": False, "errors": [], "error_message": loaded["error"],
                    "maze_matrix": None}
        validation = self._validator.validate(loaded["maze_matrix"], start_point, end_point)
        return {
            "success": True,
            "valid": validation["valid"],
            "errors": validation["errors"],
            "error_message": validation["error_message"],
            "maze_matrix": loaded["maze_matrix"],
        }

    # ----- helpers ------------------------------------------------------
    @staticmethod
    def _resolve_path(save_path, extension):
        if save_path is None or str(save_path) == "":
            raise ValueError("save_path must be a non-empty path")
        path = Path(save_path)
        if path.suffix.lower() != extension:
            raise ValueError(f"unsupported file extension '{path.suffix}'; expected '{extension}'")
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def _existing_path(load_path, extension):
        if load_path is None or str(load_path) == "":
            raise ValueError("load_path must be a non-empty path")
        path = Path(load_path)
        if path.suffix.lower() != extension:
            raise ValueError(f"unsupported file extension '{path.suffix}'; expected '{extension}'")
        if not path.is_file():
            raise ValueError(f"file not found: {path}")
        return path
