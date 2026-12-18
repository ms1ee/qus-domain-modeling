"""Maze format validation: values, data type, shape, start/end and reachability."""

import numpy as np

from algorithms.common import normalize_point, reachable_set, to_grid
from config import PATH


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: expected to be a 2-D integer numpy.ndarray with values 0 and 1.
            start_point: optional [row, col]; must be in bounds and on a path cell.
            end_point: optional [row, col]; must be in bounds and on a path cell.

        Returns:
            dict with keys:
                valid (bool), errors (list of str), message (str summary).
        """
        errors = []

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
            return self._build_result(errors)
        if maze_matrix.size == 0:
            errors.append("maze matrix is empty")
            return self._build_result(errors)
        if maze_matrix.ndim != 2:
            errors.append(
                f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s) "
                f"with shape {maze_matrix.shape}"
            )
            return self._build_result(errors)
        if maze_matrix.dtype.kind not in "iu":
            errors.append(f"maze matrix must have an integer data type, got {maze_matrix.dtype}")
            return self._build_result(errors)

        invalid_values = [int(v) for v in np.unique(maze_matrix) if int(v) not in (0, 1)]
        if invalid_values:
            errors.append(
                f"maze matrix contains invalid values {invalid_values[:10]}; "
                "only 0 (path) and 1 (wall) are allowed"
            )
            return self._build_result(errors)

        rows, cols = maze_matrix.shape
        grid = to_grid(maze_matrix)
        start = None
        end = None

        if start_point is not None:
            try:
                start = normalize_point(start_point, rows, cols, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
            else:
                if grid[start[0]][start[1]] != PATH:
                    errors.append(f"start point {start} lies on a wall")

        if end_point is not None:
            try:
                end = normalize_point(end_point, rows, cols, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
            else:
                if grid[end[0]][end[1]] != PATH:
                    errors.append(f"end point {end} lies on a wall")

        if start is not None and end is not None and not errors:
            reachable = reachable_set(grid, (start[0], start[1]))
            if (end[0], end[1]) not in reachable:
                errors.append(
                    f"end point {end} is not reachable from start point {start}"
                )

        return self._build_result(errors)

    @staticmethod
    def _build_result(errors):
        valid = not errors
        message = "Maze is valid" if valid else "; ".join(errors)
        return {"valid": valid, "errors": list(errors), "message": message}
