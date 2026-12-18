"""Maze format and solvability validation."""

import numpy as np

from algorithms.grid import normalize_point, reachable
from config import PATH_VALUE, WALL_VALUE


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with valid (bool), errors (list of str), message (str),
            start_point and end_point (normalized or None).
        """
        errors = []
        grid = None

        if maze_matrix is None:
            errors.append("maze matrix is None")
        elif not isinstance(maze_matrix, (np.ndarray, list, tuple)):
            errors.append(
                "incorrect data type: expected numpy.ndarray or list, "
                f"got {type(maze_matrix).__name__}"
            )
        else:
            try:
                arr = np.asarray(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"maze matrix cannot be converted to an array: {exc}")
                arr = None
            if arr is not None:
                if arr.size == 0:
                    errors.append("maze matrix is empty")
                elif arr.ndim != 2:
                    errors.append(
                        f"incorrect shape {arr.shape}: maze must be a 2-dimensional matrix"
                    )
                elif arr.dtype != np.bool_ and not np.issubdtype(arr.dtype, np.integer):
                    errors.append(
                        f"incorrect data type {arr.dtype}: maze values must be integers"
                    )
                else:
                    invalid = (arr != PATH_VALUE) & (arr != WALL_VALUE)
                    if np.any(invalid):
                        bad_values = np.unique(arr[invalid])[:5].tolist()
                        errors.append(
                            f"matrix contains {int(np.count_nonzero(invalid))} value(s) "
                            f"other than 0 and 1, e.g. {bad_values}"
                        )
                    else:
                        grid = arr.astype(np.uint8)

        start = None
        end = None
        if grid is not None:
            if start_point is not None:
                try:
                    start = normalize_point(start_point, grid.shape, "start_point")
                except (TypeError, ValueError) as exc:
                    errors.append(str(exc))
                else:
                    if grid[start[0], start[1]] != PATH_VALUE:
                        errors.append(f"start point {start} lies on a wall")
            if end_point is not None:
                try:
                    end = normalize_point(end_point, grid.shape, "end_point")
                except (TypeError, ValueError) as exc:
                    errors.append(str(exc))
                else:
                    if grid[end[0], end[1]] != PATH_VALUE:
                        errors.append(f"end point {end} lies on a wall")
            if start is not None and end is not None and not errors:
                if not reachable(grid, start, end):
                    errors.append(
                        f"end point {end} is not reachable from start point {start}; "
                        "the maze is disconnected"
                    )

        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "message": "maze is valid" if valid else "; ".join(errors),
            "start_point": start,
            "end_point": end,
        }
