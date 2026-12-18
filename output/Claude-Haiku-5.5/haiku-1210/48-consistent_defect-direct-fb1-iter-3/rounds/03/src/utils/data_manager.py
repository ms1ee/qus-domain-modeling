"""Saving and loading of maze matrices (JSON and NumPy formats)."""

import json
import os

import numpy as np

from algorithms.common import as_maze_array


def _checked_path(path, extension):
    """Return the path as a string after checking its type and extension."""
    if not isinstance(path, (str, bytes, os.PathLike)):
        raise TypeError(f"path must be a string or path-like object, got {type(path).__name__}")
    text = os.fspath(path)
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    if not text.lower().endswith(extension):
        raise ValueError(f"file path must end with '{extension}', got '{text}'")
    return text


class DataManager:
    """Handles persistence of maze matrices. Metadata is not stored."""

    def save_maze_json(self, maze_matrix, save_path):
        """Save a maze matrix to a JSON file.

        Returns:
            dict with success, error, save_path, file_size (bytes).
        """
        result = {"success": False, "error": None, "save_path": None, "file_size": 0}
        try:
            arr = as_maze_array(maze_matrix)
            path = _checked_path(save_path, ".json")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": arr.tolist()}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            result.update(success=True, save_path=path, file_size=os.path.getsize(path))
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = f"failed to save maze to JSON: {exc}"
        return result

    def save_maze_npy(self, maze_matrix, save_path):
        """Save a maze matrix to a NumPy .npy file.

        Returns:
            dict with success, error, save_path, file_size (bytes).
        """
        result = {"success": False, "error": None, "save_path": None, "file_size": 0}
        try:
            arr = as_maze_array(maze_matrix)
            path = _checked_path(save_path, ".npy")
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, arr, allow_pickle=False)
            result.update(success=True, save_path=path, file_size=os.path.getsize(path))
        except (TypeError, ValueError, OSError) as exc:
            result["error"] = f"failed to save maze to NPY: {exc}"
        return result

    def load_maze_npy(self, load_path):
        """Load a maze matrix from a .npy file, checking format and integrity.

        Returns:
            dict with success, error, maze_matrix (ndarray or None), load_status.
            Metadata is not loaded.
        """
        result = {"success": False, "error": None, "maze_matrix": None, "load_status": "failed"}
        try:
            path = _checked_path(load_path, ".npy")
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        if not os.path.isfile(path):
            result["error"] = f"file not found: '{path}'"
            return result
        if os.path.getsize(path) == 0:
            result["error"] = f"file is empty (corrupted): '{path}'"
            return result

        try:
            arr = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"invalid or corrupted .npy file '{path}': {exc}"
            return result

        if not isinstance(arr, np.ndarray):
            result["error"] = f"file '{path}' does not contain a numpy array"
            return result
        if arr.size == 0:
            result["error"] = f"file '{path}' contains an empty maze matrix"
            return result

        result.update(success=True, maze_matrix=arr, load_status="loaded")
        return result

    def load_maze_json(self, load_path):
        """Load a maze matrix from a JSON file written by save_maze_json.

        Returns:
            dict with success, error, maze_matrix (ndarray or None), load_status.
        """
        result = {"success": False, "error": None, "maze_matrix": None, "load_status": "failed"}
        try:
            path = _checked_path(load_path, ".json")
            if not os.path.isfile(path):
                raise ValueError(f"file not found: '{path}'")
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict) or "maze_matrix" not in payload:
                raise ValueError("JSON file does not contain a 'maze_matrix' entry")
            arr = as_maze_array(payload["maze_matrix"])
        except (TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
            result["error"] = f"failed to load maze from JSON: {exc}"
            return result
        result.update(success=True, maze_matrix=arr, load_status="loaded")
        return result
