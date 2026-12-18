"""Maze format and solvability validation."""

import numpy as np

from config import PATH, WALL
from utils.grid_utils import bfs_distances, check_in_bounds, open_mask, parse_point


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
          * matrix is a non-empty 2-D numpy.ndarray
          * data type is an integer type
          * every value is 0 (path) or 1 (wall)
          * start/end points (if given) are well-formed, in bounds and open
          * end is reachable from start (if both are given)

        Returns:
            dict with valid (bool), errors (list[str]) and error_message (str).
        """
        errors = []
        matrix_ok = False
        arr = None

        if maze_matrix is None:
            errors.append("maze matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        else:
            arr = maze_matrix
            if arr.size == 0:
                errors.append("maze matrix is empty")
            elif arr.ndim != 2:
                errors.append(f"maze matrix must be 2-dimensional, got shape {arr.shape}")
            elif not np.issubdtype(arr.dtype, np.integer):
                errors.append(f"maze matrix has an incorrect data type {arr.dtype}; integer type required")
            else:
                invalid_mask = ~np.isin(arr, (PATH, WALL))
                if invalid_mask.any():
                    bad = np.unique(arr[invalid_mask])[:5].tolist()
                    errors.append(f"maze matrix contains values other than 0 and 1: {bad}")
                else:
                    matrix_ok = True

        start = None
        end = None
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                parsed = parse_point(point, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if arr is None or not matrix_ok:
                continue
            try:
                check_in_bounds(parsed, arr.shape, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if arr[parsed[0], parsed[1]] == WALL:
                errors.append(f"{name} {list(parsed)} is a wall")
                continue
            if name == "start_point":
                start = parsed
            else:
                end = parsed

        if matrix_ok and start is not None and end is not None:
            dist = bfs_distances(open_mask(arr), start)
            if end not in dist:
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}; "
                    "the maze is disconnected"
                )

        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
        }
