"""Maze format and solvability validation."""

import numpy as np

from algorithms.grid_utils import bfs_distances, check_point_in_bounds, parse_point
from config import PATH_VALUE


class MazeValidator:
    """Checks maze matrices for format errors and start-to-end reachability."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed: ndarray type, integer dtype, 2-D non-empty shape,
        values restricted to 0/1, and (when both points are given) that the
        points are in bounds, open, and mutually reachable.

        Returns:
            dict with valid (bool), errors (list of str), error_message
            (joined str or None) and message (human-readable summary).
        """
        errors = []
        arr = None

        if maze_matrix is None:
            errors.append("incorrect data: maze_matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: expected numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        else:
            arr = maze_matrix
            if not (np.issubdtype(arr.dtype, np.integer) or arr.dtype == np.bool_):
                errors.append(f"incorrect data type {arr.dtype}: maze values must be integers")
                arr = None
            elif arr.size == 0:
                errors.append("empty maze: maze matrix contains no elements")
                arr = None
            elif arr.ndim != 2:
                errors.append(f"incorrect shape {arr.shape}: maze matrix must be 2-dimensional")
                arr = None
            else:
                invalid = ~((arr == 0) | (arr == 1))
                if invalid.any():
                    bad_values = np.unique(arr[invalid])[:5].tolist()
                    count = int(invalid.sum())
                    errors.append(
                        f"invalid values: {count} cell(s) contain values other than 0 and 1 "
                        f"(examples: {bad_values})"
                    )
                    arr = None

        start = end = None
        if start_point is not None:
            start = self._parse_point(start_point, "start_point", errors)
        if end_point is not None:
            end = self._parse_point(end_point, "end_point", errors)

        if arr is not None:
            binary = arr.astype(np.uint8)
            for name, point in (("start_point", start), ("end_point", end)):
                if point is None:
                    continue
                try:
                    check_point_in_bounds(point, binary.shape, name)
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                if binary[point] != PATH_VALUE:
                    errors.append(f"{name} {list(point)} is a wall cell")
            if start is not None and end is not None and not errors:
                reachable = bfs_distances(binary, start)
                if end not in reachable:
                    errors.append(
                        f"unreachable maze: end_point {list(end)} cannot be reached "
                        f"from start_point {list(start)}"
                    )

        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "error_message": None if valid else "; ".join(errors),
            "message": "Maze is valid" if valid else "Maze validation failed: " + "; ".join(errors),
        }

    @staticmethod
    def _parse_point(point, name, errors):
        """Parse a point, appending a descriptive error on failure."""
        try:
            return parse_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
