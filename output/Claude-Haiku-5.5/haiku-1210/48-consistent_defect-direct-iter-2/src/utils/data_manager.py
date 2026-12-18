"""Maze persistence: JSON export and validated NumPy (.npy) import."""

import json
from pathlib import Path

import numpy as np

from algorithms.grid_utils import to_maze_array


def _format_size(num_bytes):
    """Return a human-readable file size string."""
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.2f} GB"


class DataManager:
    """Saves mazes as JSON and loads mazes from .npy files."""

    def save_maze(self, maze_matrix, save_path):
        """Save a maze matrix to a .json file.

        Only the maze matrix is stored; metadata is not saved.

        Returns:
            dict with success, error, path, file_size (bytes) and file_size_text.
        """
        result = {
            "success": False,
            "error": None,
            "path": None,
            "file_size": 0,
            "file_size_text": "0 B",
        }
        try:
            arr = to_maze_array(maze_matrix)
            if save_path is None:
                raise ValueError("save_path must not be None")
            path = Path(save_path)
            if path.suffix.lower() != ".json":
                raise ValueError(f"save_path must end with .json, got {path.name!r}")
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"maze_matrix": arr.tolist()}, handle)
            size = path.stat().st_size
            result.update(
                success=True,
                path=str(path),
                file_size=size,
                file_size_text=_format_size(size),
            )
        except (ValueError, OSError, TypeError) as exc:
            result["error"] = f"failed to save maze: {exc}"
        return result

    def load_maze(self, load_path):
        """Load a maze matrix from a .npy file with format and integrity checks.

        Metadata is not loaded.

        Returns:
            dict with success, error and maze_matrix (uint8 numpy.ndarray or None).
        """
        result = {"success": False, "error": None, "maze_matrix": None}
        try:
            if load_path is None:
                raise ValueError("load_path must not be None")
            path = Path(load_path)
            if path.suffix.lower() != ".npy":
                raise ValueError(f"unsupported file format {path.suffix!r}; expected a .npy file")
            if not path.is_file():
                raise ValueError(f"file not found: {path}")
            try:
                data = np.load(path, allow_pickle=False)
            except (ValueError, OSError, EOFError) as exc:
                raise ValueError(f"file is not a valid or intact .npy file: {exc}") from exc
            if not isinstance(data, np.ndarray):
                raise ValueError("file does not contain a single numpy array (.npy format)")
            arr = to_maze_array(data)
            result.update(success=True, maze_matrix=arr)
        except ValueError as exc:
            result["error"] = f"failed to load maze: {exc}"
        return result
