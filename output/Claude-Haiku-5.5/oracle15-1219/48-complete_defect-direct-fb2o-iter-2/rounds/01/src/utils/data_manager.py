"""Maze persistence: .npy matrices with JSON metadata sidecar files."""

import datetime
import json
from pathlib import Path

import numpy as np

from maze_validator import check_matrix, check_point, is_fully_connected

METADATA_SUFFIX = ".meta.json"


class DataManager:
    """Saves and loads maze matrices together with metadata.

    Mazes are stored as <name>.npy; metadata is stored next to it in
    <name>.meta.json. Data files such as
    evaluation/inputs/disconnected_maze.npy can be loaded and validated with
    load_and_validate().
    """

    def save_maze(self, maze_matrix, save_path, metadata=None):
        """Save a maze matrix and optional metadata.

        Returns:
            dict with success, error, path, metadata_path.
        """
        result = {"success": False, "error": None, "path": None, "metadata_path": None}

        errors = check_matrix(maze_matrix)
        if errors:
            result["error"] = errors[0]
            return result
        if metadata is not None and not isinstance(metadata, dict):
            result["error"] = "metadata must be a dict or None"
            return result
        if save_path is None or str(save_path).strip() == "":
            result["error"] = "save_path must be a non-empty path"
            return result

        path = Path(save_path)
        if path.suffix.lower() != ".npy":
            path = path.with_name(path.name + ".npy")
        meta_path = path.with_name(path.stem + METADATA_SUFFIX)

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            maze = np.asarray(maze_matrix, dtype=np.uint8)
            np.save(path, maze, allow_pickle=False)
            record = {
                "format": "maze-npy-v1",
                "shape": list(maze.shape),
                "dtype": str(maze.dtype),
                "open_cells": int(np.count_nonzero(maze == 0)),
                "wall_cells": int(np.count_nonzero(maze == 1)),
                "saved_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "user_metadata": metadata or {},
            }
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, default=str)
        except OSError as exc:
            result["error"] = f"failed to save maze: {exc}"
            return result

        result.update({
            "success": True,
            "path": str(path),
            "metadata_path": str(meta_path),
        })
        return result

    def load_maze(self, load_path):
        """Load a maze from a .npy file and parse its metadata.

        Returns:
            dict with maze_matrix (uint8 or None), load_status ("success" or
            "failed"), metadata (dict), error (str or None).
        """
        result = {"maze_matrix": None, "load_status": "failed", "metadata": {}, "error": None}

        if load_path is None or str(load_path).strip() == "":
            result["error"] = "load_path must be a non-empty path"
            return result
        path = Path(load_path)
        if not path.exists():
            result["error"] = f"file not found: {path}"
            return result
        if not path.is_file():
            result["error"] = f"not a file: {path}"
            return result
        if path.suffix.lower() != ".npy":
            result["error"] = f"unsupported file format '{path.suffix}'; expected .npy"
            return result
        if path.stat().st_size == 0:
            result["error"] = "file is empty"
            return result

        try:
            data = np.load(path, allow_pickle=False)
        except (OSError, ValueError, EOFError) as exc:
            result["error"] = f"corrupted or invalid numpy file: {exc}"
            return result

        if not isinstance(data, np.ndarray):
            result["error"] = "file does not contain a single numpy array"
            return result
        errors = check_matrix(data)
        if errors:
            result["error"] = errors[0]
            return result

        metadata = {
            "shape": list(data.shape),
            "dtype": str(data.dtype),
            "open_cells": int(np.count_nonzero(data == 0)),
            "wall_cells": int(np.count_nonzero(data == 1)),
        }
        meta_path = path.with_name(path.stem + METADATA_SUFFIX)
        if meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as handle:
                    stored = json.load(handle)
                if isinstance(stored, dict):
                    metadata.update(stored)
                else:
                    metadata["metadata_warning"] = "metadata file is not a JSON object"
            except (OSError, json.JSONDecodeError) as exc:
                metadata["metadata_warning"] = f"could not parse metadata: {exc}"

        result.update({
            "maze_matrix": data.astype(np.uint8),
            "load_status": "success",
            "metadata": metadata,
        })
        return result

    def load_and_validate(self, load_path, start_point=None, end_point=None):
        """Load a maze file and check format and connectivity.

        Returns:
            dict with load_status, maze_matrix, metadata, valid (bool),
            connected (bool or None), error (str or None).
        """
        loaded = self.load_maze(load_path)
        report = {
            "load_status": loaded["load_status"],
            "maze_matrix": loaded["maze_matrix"],
            "metadata": loaded["metadata"],
            "valid": False,
            "connected": None,
            "error": loaded["error"],
        }
        if loaded["load_status"] != "success":
            return report

        maze = loaded["maze_matrix"]
        if start_point is None and end_point is None:
            report["connected"] = is_fully_connected(maze)
            if report["connected"]:
                report["valid"] = True
            else:
                report["error"] = "maze has disconnected open regions"
            return report

        if start_point is None or end_point is None:
            report["error"] = "both start_point and end_point are required for endpoint validation"
            return report
        start, error = check_point(maze, start_point, "start_point")
        if error is not None:
            report["error"] = error
            return report
        end, error = check_point(maze, end_point, "end_point")
        if error is not None:
            report["error"] = error
            return report

        from maze_validator import flood_fill
        connected = end in flood_fill(maze, start)
        report["connected"] = connected
        if connected:
            report["valid"] = True
        else:
            report["error"] = "end_point is unreachable from start_point (maze is disconnected)"
        return report
