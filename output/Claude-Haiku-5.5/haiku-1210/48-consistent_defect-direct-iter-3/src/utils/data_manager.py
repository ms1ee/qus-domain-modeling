"""Saving and loading of maze matrices in JSON and NumPy (.npy) formats.

Only the maze matrix is stored; metadata is not persisted.
"""

import json
import os

import numpy as np

from algorithms.common import check_maze


def _human_size(num_bytes):
    """Format a byte count for display."""
    size = float(num_bytes)
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.2f} {unit}" if unit != "bytes" else f"{int(size)} bytes"
        size /= 1024.0
    return f"{num_bytes} bytes"


def _ensure_directory(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def save_maze_json(maze_matrix, save_path):
    """Save a maze matrix to a .json file.

    Returns:
        dict with success, path, file_size (bytes), file_size_text and error.
    """
    result = {"success": False, "path": save_path, "file_size": 0,
              "file_size_text": "0 bytes", "error": None}
    if not isinstance(save_path, str) or not save_path:
        result["error"] = "save_path must be a non-empty string"
        return result
    if os.path.splitext(save_path)[1].lower() != ".json":
        result["error"] = "save_path must have a .json extension"
        return result
    grid, errors = check_maze(maze_matrix)
    if errors:
        result["error"] = "; ".join(errors)
        return result
    try:
        _ensure_directory(save_path)
        with open(save_path, "w", encoding="utf-8") as handle:
            json.dump({"maze_matrix": grid.tolist()}, handle)
        size = os.path.getsize(save_path)
    except OSError as exc:
        result["error"] = f"failed to save JSON file: {exc}"
        return result
    result.update(success=True, file_size=size, file_size_text=_human_size(size))
    return result


def load_maze_json(load_path):
    """Load a maze matrix from a .json file.

    Returns:
        dict with success, maze_matrix (uint8 ndarray or None) and error.
    """
    result = {"success": False, "maze_matrix": None, "error": None}
    if not isinstance(load_path, str) or not os.path.isfile(load_path):
        result["error"] = f"file not found: {load_path}"
        return result
    if os.path.splitext(load_path)[1].lower() != ".json":
        result["error"] = "load_path must have a .json extension"
        return result
    try:
        with open(load_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError) as exc:
        result["error"] = f"invalid or corrupted JSON file: {exc}"
        return result
    if not isinstance(payload, dict) or "maze_matrix" not in payload:
        result["error"] = "JSON file does not contain a 'maze_matrix' entry"
        return result
    grid, errors = check_maze(payload["maze_matrix"])
    if errors:
        result["error"] = "; ".join(errors)
        return result
    result.update(success=True, maze_matrix=grid.astype(np.uint8))
    return result


def save_maze_npy(maze_matrix, save_path):
    """Save a maze matrix to a .npy file.

    Returns:
        dict with success, path, file_size (bytes), file_size_text and error.
    """
    result = {"success": False, "path": save_path, "file_size": 0,
              "file_size_text": "0 bytes", "error": None}
    if not isinstance(save_path, str) or not save_path:
        result["error"] = "save_path must be a non-empty string"
        return result
    if os.path.splitext(save_path)[1].lower() != ".npy":
        result["error"] = "save_path must have a .npy extension"
        return result
    grid, errors = check_maze(maze_matrix)
    if errors:
        result["error"] = "; ".join(errors)
        return result
    try:
        _ensure_directory(save_path)
        np.save(save_path, grid, allow_pickle=False)
        size = os.path.getsize(save_path)
    except OSError as exc:
        result["error"] = f"failed to save NPY file: {exc}"
        return result
    result.update(success=True, file_size=size, file_size_text=_human_size(size))
    return result


def load_maze_npy(load_path):
    """Load a maze matrix from a .npy file with integrity checks.

    Metadata is not loaded. Connectivity is not checked here; use
    MazeValidator for that.

    Returns:
        dict with success, maze_matrix (ndarray or None) and error.
    """
    result = {"success": False, "maze_matrix": None, "error": None}
    if not isinstance(load_path, str) or not os.path.isfile(load_path):
        result["error"] = f"file not found: {load_path}"
        return result
    if os.path.splitext(load_path)[1].lower() != ".npy":
        result["error"] = "load_path must have a .npy extension"
        return result
    try:
        data = np.load(load_path, allow_pickle=False)
    except (OSError, ValueError, EOFError) as exc:
        result["error"] = f"invalid or corrupted NPY file: {exc}"
        return result
    if not isinstance(data, np.ndarray):
        result["error"] = "NPY file does not contain a single array"
        return result
    grid, errors = check_maze(data)
    if errors:
        result["error"] = "; ".join(errors)
        return result
    result.update(success=True, maze_matrix=np.array(grid))
    return result
