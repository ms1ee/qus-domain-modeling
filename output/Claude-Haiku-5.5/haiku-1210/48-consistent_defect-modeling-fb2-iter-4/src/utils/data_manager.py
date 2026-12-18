"""Saving and loading of maze matrices (.json save, .npy/.json load)."""

import json
import os

import numpy as np

from algorithms.common import prepare_maze


class DataManager:
    """Persist maze matrices to disk.

    Only the maze matrix is stored. Metadata is not saved or restored.
    """

    def __init__(self):
        self.save_path = None
        self.file_size = 0

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix as JSON.

        Returns:
            dict with keys success, error, save_path, file_size.
        """
        failure = {"success": False, "save_path": None, "file_size": 0}
        try:
            maze = prepare_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {**failure, "error": str(exc)}
        if not isinstance(save_path, str) or not save_path:
            return {**failure, "error": "save_path must be a non-empty string"}
        if os.path.splitext(save_path)[1].lower() != ".json":
            return {**failure, "error": "save_path must end with .json"}
        try:
            directory = os.path.dirname(os.path.abspath(save_path))
            os.makedirs(directory, exist_ok=True)
            payload = {"maze_matrix": maze.astype(int).tolist()}
            with open(save_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            self.file_size = os.path.getsize(save_path)
        except OSError as exc:
            return {**failure, "error": f"failed to write file: {exc}"}
        self.save_path = save_path
        return {
            "success": True,
            "error": None,
            "save_path": save_path,
            "file_size": self.file_size,
        }

    def load_maze(self, load_path):
        """Load a maze matrix from .npy (or .json) and validate it.

        Returns:
            dict with keys success, error, maze_matrix, load_status.
        """
        failure = {"success": False, "maze_matrix": None, "load_status": "failed"}
        if not isinstance(load_path, str) or not load_path:
            return {**failure, "error": "load_path must be a non-empty string"}
        if not os.path.isfile(load_path):
            return {**failure, "error": f"file not found: {load_path}"}
        extension = os.path.splitext(load_path)[1].lower()
        try:
            if extension == ".npy":
                data = np.load(load_path, allow_pickle=False)
            elif extension == ".json":
                with open(load_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                if not isinstance(payload, dict) or "maze_matrix" not in payload:
                    return {**failure, "error": "JSON file lacks a 'maze_matrix' key"}
                data = np.asarray(payload["maze_matrix"])
            else:
                return {**failure, "error": f"unsupported file format '{extension}'"}
        except Exception as exc:  # corrupted or non-npy content
            return {**failure, "error": f"invalid or corrupted file: {exc}"}
        try:
            maze = prepare_maze(data)
        except (TypeError, ValueError) as exc:
            return {**failure, "error": f"invalid maze data: {exc}"}
        return {
            "success": True,
            "error": None,
            "maze_matrix": maze,
            "load_status": "loaded",
        }
