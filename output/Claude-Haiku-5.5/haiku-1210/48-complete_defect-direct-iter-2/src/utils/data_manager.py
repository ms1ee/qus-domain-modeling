"""Maze persistence: save and load .npy mazes with JSON metadata sidecars."""

import datetime
import json
import os

import numpy as np

from algorithms.common import inspect_maze
from config import PATH, WALL


class DataManager:
    """Save and load maze matrices stored in numpy (.npy) format."""

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and its metadata.

        The maze is written to ``save_path`` (a ``.npy`` extension is added if
        missing). Metadata is written to a sidecar ``.json`` file next to it.

        Returns:
            dict with keys success, path, metadata_path and error.
        """
        result = {"success": False, "path": None, "metadata_path": None, "error": None}
        try:
            maze, errors = inspect_maze(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            if not isinstance(save_path, (str, os.PathLike)) or not os.fspath(save_path).strip():
                raise TypeError("save_path must be a non-empty string path")
            if metadata is not None and not isinstance(metadata, dict):
                raise TypeError("metadata must be a dict or None")

            path = os.fspath(save_path)
            if not path.lower().endswith(".npy"):
                path += ".npy"
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            np.save(path, maze, allow_pickle=False)

            meta_path = os.path.splitext(path)[0] + ".json"
            payload = {
                "shape": list(maze.shape),
                "dtype": str(maze.dtype),
                "wall_count": int(np.count_nonzero(maze == WALL)),
                "open_count": int(np.count_nonzero(maze == PATH)),
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "user_metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, default=str)

            result.update(success=True, path=path, metadata_path=meta_path)
        except (OSError, TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def load_maze(self, load_path):
        """Load and validate a maze from a ``.npy`` file.

        Metadata is parsed automatically: shape, wall and open counts are
        computed, and the sidecar ``.json`` file is merged in when present.

        Returns:
            dict with keys success, maze_matrix, metadata, load_status
            ('success' or 'failed'), warnings and error.
        """
        result = {
            "success": False,
            "maze_matrix": None,
            "metadata": {},
            "load_status": "failed",
            "warnings": [],
            "error": None,
        }
        try:
            path = os.fspath(load_path)
        except TypeError:
            result["error"] = "load_path must be a string path"
            return result

        if not path.lower().endswith(".npy"):
            result["error"] = "unsupported file format: expected a .npy file"
            return result
        if not os.path.isfile(path):
            result["error"] = f"file not found: {path}"
            return result

        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"file is not a valid .npy file or is corrupted: {exc}"
            return result

        maze, errors = inspect_maze(data)
        if errors:
            result["error"] = "integrity check failed: " + "; ".join(errors)
            return result

        metadata = {
            "file": path,
            "shape": list(maze.shape),
            "wall_count": int(np.count_nonzero(maze == WALL)),
            "open_count": int(np.count_nonzero(maze == PATH)),
        }
        meta_path = os.path.splitext(path)[0] + ".json"
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    sidecar = json.load(handle)
                if isinstance(sidecar, dict):
                    metadata["sidecar"] = sidecar
                else:
                    result["warnings"].append("sidecar metadata is not a JSON object")
            except (OSError, json.JSONDecodeError) as exc:
                result["warnings"].append(f"could not read sidecar metadata: {exc}")

        result.update(
            success=True,
            maze_matrix=maze,
            metadata=metadata,
            load_status="success",
        )
        return result
