"""Saving, loading and validating maze data (.npy with optional .json metadata)."""

import json
import os

import numpy as np

from algorithms.common import check_maze_array
from config import MAZE_FILE_EXTENSION, METADATA_FILE_EXTENSION
from maze_validator import MazeValidator


def _maze_path(path):
    """Ensure the path ends with the maze file extension."""
    text = str(path)
    if not text.lower().endswith(MAZE_FILE_EXTENSION):
        text += MAZE_FILE_EXTENSION
    return text


def _metadata_path(maze_path):
    """Return the sidecar metadata path for a maze file."""
    return os.path.splitext(maze_path)[0] + METADATA_FILE_EXTENSION


def save_maze(maze_matrix, save_path, metadata=None):
    """Save a maze matrix as .npy plus a .json sidecar with metadata.

    The .npy extension is appended when missing. Returns a dict with:
    success, path (actual file written), metadata_path, message.
    """
    if not isinstance(save_path, (str, os.PathLike)) or not str(save_path).strip():
        return {"success": False, "path": None, "metadata_path": None,
                "message": "save_path must be a non-empty string"}
    if metadata is not None and not isinstance(metadata, dict):
        return {"success": False, "path": None, "metadata_path": None,
                "message": "metadata must be a dictionary or None"}
    try:
        maze = check_maze_array(maze_matrix)
    except ValueError as exc:
        return {"success": False, "path": None, "metadata_path": None,
                "message": f"cannot save invalid maze: {exc}"}

    path = _maze_path(save_path)
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        np.save(path, maze)
        meta_path = _metadata_path(path)
        payload = {
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "metadata": metadata if metadata is not None else {},
        }
        with open(meta_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, default=str)
    except (OSError, TypeError, ValueError) as exc:
        return {"success": False, "path": None, "metadata_path": None,
                "message": f"failed to save maze: {exc}"}

    return {"success": True, "path": path, "metadata_path": meta_path,
            "message": f"saved maze of shape {maze.shape[0]}x{maze.shape[1]} to {path}"}


def _resolve_load_path(load_path):
    """Return the existing file path for load_path, trying the .npy suffix too."""
    path = str(load_path)
    if os.path.isfile(path):
        return path
    candidate = _maze_path(path)
    if os.path.isfile(candidate):
        return candidate
    return path


def load_maze(load_path):
    """Load a maze matrix and its metadata.

    The .npy extension is optional when loading. Returns a dict with:
    success, maze_matrix (uint8 array or None), metadata (dict), message.
    Connectivity is not enforced here; use load_and_validate or MazeValidator.
    """
    def fail(message):
        return {"success": False, "maze_matrix": None, "metadata": {}, "message": message}

    if not isinstance(load_path, (str, os.PathLike)) or not str(load_path).strip():
        return fail("load_path must be a non-empty string")
    path = _resolve_load_path(load_path)
    if not os.path.isfile(path):
        return fail(f"file not found: {path}")
    if not path.lower().endswith(MAZE_FILE_EXTENSION):
        return fail(f"unsupported file format for {path}; expected {MAZE_FILE_EXTENSION}")
    try:
        raw = np.load(path, allow_pickle=False)
    except (OSError, ValueError) as exc:
        return fail(f"failed to read {path}: {exc}")
    try:
        maze = check_maze_array(raw)
    except ValueError as exc:
        return fail(f"invalid maze data in {path}: {exc}")

    metadata = {}
    message = f"loaded maze of shape {maze.shape[0]}x{maze.shape[1]} from {path}"
    meta_path = _metadata_path(path)
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict) and isinstance(payload.get("metadata"), dict):
                metadata = payload["metadata"]
        except (OSError, json.JSONDecodeError) as exc:
            message += f" (metadata ignored: {exc})"

    return {"success": True, "maze_matrix": maze, "metadata": metadata, "message": message}


def load_and_validate(load_path, start_point=None, end_point=None):
    """Load a maze file and validate it, including connectivity.

    Returns a dict with: success (load succeeded), valid (validation result),
    maze_matrix, metadata, errors, error_message, message.
    """
    loaded = load_maze(load_path)
    if not loaded["success"]:
        return {"success": False, "valid": False, "maze_matrix": None, "metadata": {},
                "errors": [loaded["message"]], "error_message": loaded["message"],
                "message": loaded["message"]}
    validation = MazeValidator().validate(loaded["maze_matrix"], start_point, end_point)
    return {"success": True, "valid": validation["valid"],
            "maze_matrix": loaded["maze_matrix"], "metadata": loaded["metadata"],
            "errors": validation["errors"], "error_message": validation["error_message"],
            "message": loaded["message"]}
