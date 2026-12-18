"""Save, load and metadata management for maze numpy (.npy) files.

Each maze is stored as a .npy file. Metadata is stored in a sidecar JSON file
with the same base name (for example maze.npy -> maze.json).
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from algorithms.common import check_maze_array
from config import MAZE_DTYPE, METADATA_EXTENSION, NPY_EXTENSION


def _json_default(obj):
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    return str(obj)


class DataManager:
    """Save and load maze matrices with metadata."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze to a .npy file with metadata in a sidecar JSON file.

        Returns a dict with success (bool), error (str or None), file_path,
        file_size_bytes, metadata_path and metadata_size_bytes.
        """
        result = {
            "success": False,
            "error": None,
            "file_path": None,
            "file_size_bytes": 0,
            "metadata_path": None,
            "metadata_size_bytes": 0,
        }
        try:
            if metadata is not None and not isinstance(metadata, dict):
                raise ValueError("metadata must be a dict or None")
            if save_path is None or str(save_path).strip() == "":
                raise ValueError("save path must be a non-empty string")
            maze = check_maze_array(maze_matrix).astype(MAZE_DTYPE)

            path = Path(save_path)
            if path.suffix.lower() != NPY_EXTENSION:
                path = path.with_suffix(NPY_EXTENSION)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, maze, allow_pickle=False)

            meta_path = path.with_suffix(METADATA_EXTENSION)
            record = {
                "format": "numpy-npy",
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "dtype": str(maze.dtype),
                "wall_count": int(np.count_nonzero(maze == 1)),
                "path_count": int(np.count_nonzero(maze == 0)),
                "saved_at": datetime.now(timezone.utc).isoformat(),
                "metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(record, fh, indent=2, default=_json_default)

            result.update(
                {
                    "success": True,
                    "file_path": str(path),
                    "file_size_bytes": os.path.getsize(path),
                    "metadata_path": str(meta_path),
                    "metadata_size_bytes": os.path.getsize(meta_path),
                }
            )
        except (ValueError, OSError, TypeError) as exc:
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze from a .npy file.

        Validates that the file exists, is a readable .npy array, and holds a
        2D 0/1 matrix. Non-uint8 integer data is converted to uint8 with a
        warning. Metadata is parsed from the sidecar JSON file when present.

        Returns a dict with success (bool), error (str or None), maze_matrix,
        metadata (dict) and warnings (list[str]).
        """
        result = {
            "success": False,
            "error": None,
            "maze_matrix": None,
            "metadata": {},
            "warnings": [],
        }
        try:
            if load_path is None or str(load_path).strip() == "":
                raise ValueError("load path must be a non-empty string")
            path = Path(load_path)
            if not path.exists():
                raise ValueError(f"file not found: {path}")
            if path.suffix.lower() != NPY_EXTENSION:
                raise ValueError(f"unsupported file format '{path.suffix}', expected .npy")
            try:
                data = np.load(path, allow_pickle=False)
            except (OSError, ValueError) as exc:
                raise ValueError(f"failed to read npy file (corrupted or invalid): {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("npy file does not contain a single array")

            maze = check_maze_array(data)
            if maze.dtype != MAZE_DTYPE:
                result["warnings"].append(f"dtype {maze.dtype} converted to uint8")
                maze = maze.astype(MAZE_DTYPE)

            meta_path = path.with_suffix(METADATA_EXTENSION)
            if meta_path.exists():
                try:
                    with open(meta_path, "r", encoding="utf-8") as fh:
                        parsed = json.load(fh)
                    if isinstance(parsed, dict):
                        result["metadata"] = parsed
                    else:
                        result["warnings"].append("metadata file does not contain a JSON object")
                except (OSError, json.JSONDecodeError) as exc:
                    result["warnings"].append(f"metadata file could not be parsed: {exc}")
            else:
                result["metadata"] = {
                    "shape": [int(maze.shape[0]), int(maze.shape[1])],
                    "dtype": str(maze.dtype),
                }

            result.update({"success": True, "maze_matrix": maze})
        except ValueError as exc:
            result["error"] = str(exc)
        return result
