"""Saving and loading mazes in numpy (.npy) format with JSON metadata sidecars."""

import json
import os

import numpy as np

from config import DATA_FILE_EXTENSION, METADATA_EXTENSION
from algorithms.common import coerce_maze
from maze_validator import MazeValidator


class DataManager:
    """Persist maze matrices and their metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to a .npy file with a .json metadata sidecar.

        Args:
            maze_matrix: maze matrix (0/1 values).
            save_path: destination path; ".npy" is appended if missing.
            metadata: optional dict of extra information.

        Returns:
            dict with success, path, metadata_path, error.
        """
        failure = {"success": False, "path": None, "metadata_path": None}
        try:
            maze = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {**failure, "error": str(exc)}
        if not isinstance(save_path, str) or not save_path.strip():
            return {**failure, "error": "save_path must be a non-empty string"}
        if metadata is not None and not isinstance(metadata, dict):
            return {**failure, "error": "metadata must be a dict or None"}

        path = save_path
        if not path.endswith(DATA_FILE_EXTENSION):
            path += DATA_FILE_EXTENSION
        directory = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze, allow_pickle=False)
        except OSError as exc:
            return {**failure, "error": f"cannot write maze file: {exc}"}

        meta = dict(metadata or {})
        meta.update({
            "rows": int(maze.shape[0]),
            "columns": int(maze.shape[1]),
            "dtype": "uint8",
            "file_format": "npy",
            "format_version": 1,
        })
        meta_path = os.path.splitext(path)[0] + METADATA_EXTENSION
        try:
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, indent=2, default=str)
        except OSError as exc:
            return {**failure, "path": path, "error": f"cannot write metadata: {exc}"}

        return {"success": True, "path": path, "metadata_path": meta_path, "error": None}

    def load_maze(self, load_path):
        """Load a maze from a .npy file and parse its metadata sidecar.

        The file must contain a non-empty 2-D numeric array whose values are
        within the maze value range {0, 1}. Connectivity is reported in the
        'validation' entry and does not make the load fail.

        Returns:
            dict with success (bool), maze_matrix (ndarray or None), metadata (dict),
            file_format ("npy"), load_status (str), validation (dict or None) and error.
        """
        result = {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "file_format": None,
            "load_status": "failed",
            "validation": None,
            "error": None,
        }

        def fail(message):
            result["error"] = message
            result["load_status"] = message
            return result

        if not isinstance(load_path, str) or not load_path.strip():
            return fail("load_path must be a non-empty string")
        if not os.path.isfile(load_path):
            return fail(f"file not found: {load_path}")
        if not load_path.lower().endswith(DATA_FILE_EXTENSION):
            return fail(f"unsupported file format; expected {DATA_FILE_EXTENSION}")
        try:
            arr = np.load(load_path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            return fail(f"corrupted or unreadable numpy file: {exc}")
        if not isinstance(arr, np.ndarray):
            return fail("file does not contain a numpy array")
        if arr.size == 0:
            return fail("loaded maze matrix is empty")
        if arr.ndim != 2:
            return fail(f"loaded maze must be 2-D, got {arr.ndim}-D")
        if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
            return fail(f"loaded maze has non-numeric dtype {arr.dtype}")
        if not np.isin(arr, (0, 1)).all():
            bad_values = np.unique(arr[~np.isin(arr, (0, 1))])[:5].tolist()
            return fail(f"loaded maze values outside the range {{0, 1}}, e.g. {bad_values}")

        metadata = {}
        meta_path = os.path.splitext(load_path)[0] + METADATA_EXTENSION
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    parsed = json.load(handle)
                if isinstance(parsed, dict):
                    metadata = parsed
                else:
                    metadata = {"metadata_warning": "metadata is not a JSON object"}
            except (OSError, json.JSONDecodeError) as exc:
                metadata = {"metadata_warning": f"unreadable metadata: {exc}"}

        result.update({
            "success": True,
            "maze_matrix": arr,
            "metadata": metadata,
            "file_format": "npy",
            "load_status": "loaded",
            "validation": MazeValidator().validate(arr),
        })
        return result
