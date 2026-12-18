"""Save and load mazes as .npy files with optional JSON metadata sidecars."""

import json
from collections.abc import Mapping
from pathlib import Path

import numpy as np

from algorithms.common import check_maze
from config import MAZE_FILE_SUFFIX, METADATA_FILE_SUFFIX


def _json_default(obj):
    """Make numpy values and other objects JSON serialisable."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, Path):
        return str(obj)
    return str(obj)


def _resolve_save_path(save_path):
    if not isinstance(save_path, (str, Path)):
        raise TypeError("save_path must be a string or pathlib.Path")
    path = Path(save_path)
    if path.suffix == "":
        path = path.with_suffix(MAZE_FILE_SUFFIX)
    if path.suffix != MAZE_FILE_SUFFIX:
        raise ValueError(f"save_path must end with '{MAZE_FILE_SUFFIX}', got '{path.suffix}'")
    return path


def save_maze(maze_matrix, save_path, metadata=None):
    """Save a maze to a .npy file, with metadata in a companion .json file.

    Returns a dict: success (bool), save_path, metadata_path, error (str or None).
    """
    result = {"success": False, "save_path": None, "metadata_path": None, "error": None}
    try:
        maze = check_maze(maze_matrix)
        path = _resolve_save_path(save_path)
        if metadata is not None and not isinstance(metadata, Mapping):
            raise TypeError("metadata must be a dictionary or None")
        meta = dict(metadata) if metadata is not None else {}
        meta.update(
            {
                "format": "maze-npy-v1",
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "open_cells": int(np.count_nonzero(maze == 0)),
            }
        )
        meta_json = json.dumps(meta, indent=2, default=_json_default)
    except (TypeError, ValueError) as exc:
        result["error"] = str(exc)
        return result

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as handle:
            np.save(handle, maze)
        meta_path = path.with_suffix(METADATA_FILE_SUFFIX)
        meta_path.write_text(meta_json, encoding="utf-8")
    except OSError as exc:
        result["error"] = f"failed to write maze file: {exc}"
        return result

    result.update(success=True, save_path=str(path), metadata_path=str(meta_path))
    return result


def load_maze(load_path):
    """Load a maze from a .npy file and its optional companion .json metadata.

    Returns a dict: success (bool), maze_matrix (uint8 ndarray or None),
    metadata (dict), error (str or None). Connectivity is not enforced here;
    use MazeValidator for that check.
    """
    result = {"success": False, "maze_matrix": None, "metadata": {}, "error": None}
    try:
        if not isinstance(load_path, (str, Path)):
            raise TypeError("load_path must be a string or pathlib.Path")
        path = Path(load_path)
        if path.suffix != MAZE_FILE_SUFFIX:
            raise ValueError(f"load_path must end with '{MAZE_FILE_SUFFIX}'")
        if not path.is_file():
            raise FileNotFoundError(f"maze file not found: {path}")
        with open(path, "rb") as handle:
            array = np.load(handle, allow_pickle=False)
        maze = check_maze(array)
        meta_path = path.with_suffix(METADATA_FILE_SUFFIX)
        metadata = {}
        if meta_path.is_file():
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            if not isinstance(metadata, dict):
                raise ValueError("metadata file must contain a JSON object")
    except FileNotFoundError as exc:
        result["error"] = str(exc)
        return result
    except OSError as exc:
        result["error"] = f"failed to read maze file: {exc}"
        return result
    except (TypeError, ValueError) as exc:
        result["error"] = f"invalid maze file: {exc}"
        return result

    result.update(success=True, maze_matrix=maze, metadata=metadata)
    return result
