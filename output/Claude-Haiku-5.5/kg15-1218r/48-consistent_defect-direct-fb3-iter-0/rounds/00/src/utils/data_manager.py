"""Saving and loading maze matrices in JSON and numpy formats."""

import json
import os

import numpy as np

from algorithms.common import prepare_maze

SUPPORTED_SAVE_EXTENSIONS = (".json", ".npy")
SUPPORTED_LOAD_EXTENSIONS = (".npy", ".json")


class DataManager:
    """Persists maze matrices. Metadata is intentionally not stored."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix to a .json or .npy file.

        Returns:
            dict with success (bool), save_path, file_size_bytes and error.
        """
        if not isinstance(save_path, str) or not save_path.strip():
            return self._save_fail("save_path must be a non-empty string", save_path)
        try:
            maze = prepare_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._save_fail(str(exc), save_path)

        ext = os.path.splitext(save_path)[1].lower()
        if ext not in SUPPORTED_SAVE_EXTENSIONS:
            return self._save_fail(
                f"unsupported save format {ext or '(none)'!r}; use .json or .npy",
                save_path,
            )
        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            if ext == ".json":
                with open(save_path, "w", encoding="utf-8") as handle:
                    json.dump({"maze_matrix": maze.tolist()}, handle)
            else:
                np.save(save_path, maze, allow_pickle=False)
            size = os.path.getsize(save_path)
        except OSError as exc:
            return self._save_fail(f"failed to write file: {exc}", save_path)

        return {
            "success": True,
            "save_path": save_path,
            "file_size_bytes": int(size),
            "error": None,
        }

    def load_maze(self, load_path):
        """Load and validate a maze matrix from a .npy (or .json) file.

        Returns:
            dict with success (bool), maze_matrix (ndarray or None),
            load_path and error.
        """
        if not isinstance(load_path, str) or not load_path.strip():
            return self._load_fail("load_path must be a non-empty string", load_path)
        if not os.path.isfile(load_path):
            return self._load_fail(f"file not found: {load_path}", load_path)

        ext = os.path.splitext(load_path)[1].lower()
        if ext not in SUPPORTED_LOAD_EXTENSIONS:
            return self._load_fail(
                f"unsupported load format {ext or '(none)'!r}; expected .npy", load_path
            )
        try:
            if ext == ".npy":
                raw = np.load(load_path, allow_pickle=False)
            else:
                with open(load_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    return self._load_fail("JSON file lacks a 'maze_matrix' entry", load_path)
                raw = np.array(payload["maze_matrix"])
        except (OSError, ValueError, EOFError) as exc:
            return self._load_fail(f"corrupted or invalid file: {exc}", load_path)

        try:
            maze = prepare_maze(raw)
        except (TypeError, ValueError) as exc:
            return self._load_fail(f"invalid maze data: {exc}", load_path)

        return {
            "success": True,
            "maze_matrix": maze,
            "load_path": load_path,
            "error": None,
        }

    @staticmethod
    def _save_fail(message, save_path):
        return {"success": False, "save_path": save_path, "file_size_bytes": 0, "error": message}

    @staticmethod
    def _load_fail(message, load_path):
        return {"success": False, "maze_matrix": None, "load_path": load_path, "error": message}
