"""Saving and loading maze matrices with JSON metadata sidecars."""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any, Dict, Optional, Union

import numpy as np

import config
from maze_validator import MazeValidator

PathLike = Union[str, Path]


def _json_safe(obj: Any) -> Any:
    """Recursively convert an object into JSON-serialisable types."""
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return _json_safe(obj.tolist())
    if isinstance(obj, np.generic):
        return obj.item()
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    return str(obj)


def metadata_path_for(npy_path: PathLike) -> Path:
    """Return the sidecar metadata path for a .npy maze file."""
    path = Path(npy_path)
    return path.with_name(path.stem + config.METADATA_SUFFIX)


def save_maze(maze_matrix: Any, save_path: PathLike, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Save a maze matrix as .npy with an optional JSON metadata sidecar.

    Returns a dict with keys: success (bool), path, metadata_path, error.
    """
    result: Dict[str, Any] = {"success": False, "path": None, "metadata_path": None, "error": None}
    try:
        if save_path is None or str(save_path).strip() == "":
            raise ValueError("save_path must be a non-empty path")
        if metadata is not None and not isinstance(metadata, dict):
            raise ValueError(f"metadata must be a dict or None, got {type(metadata).__name__}")

        report = MazeValidator().validate(maze_matrix)
        if not report["valid"]:
            raise ValueError(f"invalid maze matrix: {report['error_message']}")

        path = Path(save_path)
        if path.suffix.lower() != config.MAZE_FILE_EXTENSION:
            path = Path(str(path) + config.MAZE_FILE_EXTENSION)
        path.parent.mkdir(parents=True, exist_ok=True)

        arr = np.asarray(maze_matrix).astype(np.uint8)
        np.save(str(path), arr)

        meta: Dict[str, Any] = {
            "format": config.METADATA_FORMAT_TAG,
            "shape": [int(arr.shape[0]), int(arr.shape[1])],
            "dtype": "uint8",
            "wall_count": int(np.count_nonzero(arr == 1)),
            "open_count": int(np.count_nonzero(arr == 0)),
            "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        if metadata:
            meta["user"] = _json_safe(metadata)

        meta_path = metadata_path_for(path)
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)

        result.update({"success": True, "path": str(path), "metadata_path": str(meta_path)})
    except (ValueError, OSError) as exc:
        result["error"] = str(exc)
    return result


def load_maze(load_path: PathLike) -> Dict[str, Any]:
    """Load and validate a .npy maze file and parse its metadata.

    Returns a dict with keys: success (bool), maze_matrix (ndarray or None),
    metadata (dict or None), error (str or None). Metadata comes from the JSON
    sidecar when present; otherwise it is inferred from the matrix itself.
    """
    result: Dict[str, Any] = {"success": False, "maze_matrix": None, "metadata": None, "error": None}
    try:
        if load_path is None or str(load_path).strip() == "":
            raise ValueError("load_path must be a non-empty path")
        path = Path(load_path)
        if not path.exists():
            raise ValueError(f"file not found: {path}")
        if path.is_dir():
            raise ValueError(f"load_path is a directory, expected a file: {path}")
        if path.suffix.lower() != config.MAZE_FILE_EXTENSION:
            raise ValueError(f"unsupported file format {path.suffix!r}; expected a .npy file")

        try:
            data = np.load(str(path), allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            raise ValueError(f"file is not a valid .npy file or is corrupted: {exc}") from exc
        if not isinstance(data, np.ndarray):
            raise ValueError("file does not contain a single array (expected a .npy maze matrix)")

        report = MazeValidator().validate(data)
        if not report["valid"]:
            raise ValueError(f"loaded maze failed validation: {report['error_message']}")

        arr = data.astype(np.uint8)
        wall_count = int(np.count_nonzero(arr == 1))
        metadata: Dict[str, Any] = {
            "shape": [int(arr.shape[0]), int(arr.shape[1])],
            "dtype": str(data.dtype),
            "total_cells": int(arr.size),
            "wall_count": wall_count,
            "open_count": int(arr.size - wall_count),
            "connected": report["connected"],
            "source_path": str(path),
            "metadata_source": "inferred",
        }
        meta_file = metadata_path_for(path)
        if meta_file.exists():
            try:
                with open(meta_file, "r", encoding="utf-8") as fh:
                    saved = json.load(fh)
                if isinstance(saved, dict):
                    metadata.update(saved)
                    metadata["metadata_source"] = "sidecar"
            except (OSError, json.JSONDecodeError):
                metadata["metadata_warning"] = "metadata sidecar could not be parsed; inferred metadata used"

        result.update({
            "success": True,
            "maze_matrix": arr,
            "metadata": metadata,
            "warnings": report["warnings"],
        })
    except (ValueError, OSError) as exc:
        result["error"] = str(exc)
    return result
