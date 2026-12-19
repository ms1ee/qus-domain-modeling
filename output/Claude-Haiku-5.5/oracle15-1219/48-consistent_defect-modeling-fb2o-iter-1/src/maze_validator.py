"""Maze format and solvability validation."""

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import parse_point


class MazeValidator:
    """Validates maze matrices and optional start/end reachability."""

    def __init__(self, strict_mode=True):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: numpy.ndarray or list to check.
            start_point: optional [row, col] start.
            end_point: optional [row, col] end.

        Returns:
            dict with valid (bool), is_valid (bool) and error_messages (list of str).
        """
        errors = []
        arr = self._coerce(maze_matrix, errors)
        if arr is None:
            return self._result(errors)
        if arr.size == 0:
            errors.append("Maze matrix is empty")
            return self._result(errors)

        is_numeric = np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_
        if not is_numeric:
            errors.append(f"Maze matrix contains non-numeric values (dtype {arr.dtype})")
        else:
            if self.strict_mode:
                if not (np.issubdtype(arr.dtype, np.integer) or arr.dtype == np.bool_):
                    errors.append(f"Incorrect data type {arr.dtype}; integer matrix expected")
                if arr.ndim != 2:
                    errors.append(
                        f"Incorrect shape {arr.shape}; a 2-dimensional matrix is expected"
                    )
            invalid = np.unique(arr[~np.isin(arr, [0, 1])])
            if invalid.size > 0:
                errors.append(
                    "Maze matrix contains values other than 0 and 1: "
                    f"{invalid.tolist()[:10]}"
                )

        if start_point is None and end_point is None:
            return self._result(errors)
        if arr.ndim != 2 or not is_numeric:
            return self._result(errors)

        try:
            points = []
            for name, point in (("start_point", start_point), ("end_point", end_point)):
                if point is not None:
                    points.append((name, parse_point(point, name)))
        except ValueError as exc:
            errors.append(str(exc))
            return self._result(errors)

        rows, cols = arr.shape
        for name, point in points:
            if not (0 <= point[0] < rows and 0 <= point[1] < cols):
                errors.append(f"{name} {list(point)} is out of bounds for shape {arr.shape}")
            elif arr[point] != 0:
                errors.append(f"{name} {list(point)} is a wall")

        if start_point is not None and end_point is not None and not errors:
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
            result = BFSSolver().solve(arr, start, end)
            if not result["found_solution"]:
                errors.append(
                    f"End point {list(end)} is not reachable from start point {list(start)}"
                )
        return self._result(errors)

    @staticmethod
    def _coerce(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("Maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix
        if isinstance(maze_matrix, (list, tuple)):
            try:
                return np.asarray(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"Maze matrix could not be converted to an array: {exc}")
                return None
        errors.append(
            f"Maze matrix must be numpy.ndarray or list, got {type(maze_matrix).__name__}"
        )
        return None

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "is_valid": not errors,
            "error_messages": list(errors),
        }
