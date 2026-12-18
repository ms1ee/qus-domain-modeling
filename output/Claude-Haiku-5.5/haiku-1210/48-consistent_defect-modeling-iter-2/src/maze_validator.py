"""Maze format and connectivity validation."""
import os

import numpy as np

from algorithms.grid_utils import is_reachable, normalize_coordinate
from utils.data_manager import DataManager


class MazeValidator:
    """Checks maze matrices for format errors and start/end reachability.

    Checks: integer data type, 2-D shape, value range (only 0 and 1),
    start/end points inside the maze and on path cells, and reachability.
    """

    def __init__(self):
        self.check_rules = [
            "data_type",
            "shape",
            "value_range",
            "endpoints",
            "reachability",
        ]

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        A string or path-like input is treated as a .npy file path and loaded
        through DataManager first.

        Returns:
            dict with valid (bool), is_valid (bool), errors (list of str),
            error_messages (same list) and message (str).
        """
        errors = []
        if isinstance(maze_matrix, (str, os.PathLike)):
            loaded = DataManager().load_maze(maze_matrix)
            if not loaded["success"]:
                return self._build_result([loaded["error"]])
            maze_matrix = loaded["maze_matrix"]

        arr = None
        if maze_matrix is None:
            errors.append("Maze matrix is missing (None).")
        else:
            try:
                arr = np.asarray(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"Maze matrix cannot be converted to an array: {exc}")

        shape_ok = False
        if arr is not None:
            if arr.size == 0:
                errors.append("Maze matrix is empty.")
            elif not np.issubdtype(arr.dtype, np.integer):
                errors.append(
                    f"Incorrect data type '{arr.dtype}': maze matrices must contain integer values."
                )
            elif arr.ndim != 2:
                errors.append(
                    f"Incorrect shape {arr.shape}: maze matrices must be 2-dimensional."
                )
            else:
                shape_ok = True
                invalid = ~np.isin(arr, (0, 1))
                if np.any(invalid):
                    bad = np.unique(arr[invalid])
                    errors.append(
                        f"Maze matrix contains {int(invalid.sum())} value(s) other than 0 and 1 "
                        f"(found {bad[:5].tolist()})."
                    )

        coords = {}
        for label, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = normalize_coordinate(point, label)
            except (ValueError, TypeError) as exc:
                errors.append(str(exc))
                continue
            if not shape_ok:
                continue
            if not (0 <= coord[0] < arr.shape[0] and 0 <= coord[1] < arr.shape[1]):
                errors.append(
                    f"{label} {list(coord)} is out of bounds for maze shape {arr.shape}."
                )
                continue
            if arr[coord] != 0:
                errors.append(f"{label} {list(coord)} is a wall (value 1), not a path cell.")
                continue
            coords[label] = coord

        if shape_ok and "start_point" in coords and "end_point" in coords:
            open_mask = arr == 0
            if not is_reachable(open_mask, coords["start_point"], coords["end_point"]):
                errors.append(
                    f"No path exists from start_point {list(coords['start_point'])} "
                    f"to end_point {list(coords['end_point'])}: the maze is disconnected."
                )

        return self._build_result(errors)

    @staticmethod
    def _build_result(errors):
        valid = not errors
        return {
            "valid": valid,
            "is_valid": valid,
            "errors": list(errors),
            "error_messages": list(errors),
            "message": "Maze is valid." if valid else "; ".join(errors),
        }
