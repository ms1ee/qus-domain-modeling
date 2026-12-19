"""Maze format and endpoint validation."""

import numpy as np

from algorithms.common import bfs_distances, parse_point
from config import MAZE_PATH_VALUE


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks: presence, array/list type, non-empty, 2-D shape, integer dtype,
        values restricted to 0 and 1, start/end coordinates in bounds and open,
        and reachability from start to end (when both are given).

        Returns:
            dict with valid (bool), errors (list of str) and message (str).
        """
        errors = []
        arr = self._to_array(maze_matrix, errors)
        if arr is not None:
            self._check_structure(arr, errors)

        if arr is not None and not errors:
            start = self._check_point(start_point, arr.shape, "start_point", errors)
            end = self._check_point(end_point, arr.shape, "end_point", errors)
            if start is not None and arr[start] != MAZE_PATH_VALUE:
                errors.append(f"start_point {list(start)} is a wall, not a passable cell.")
            if end is not None and arr[end] != MAZE_PATH_VALUE:
                errors.append(f"end_point {list(end)} is a wall, not a passable cell.")
            if start is not None and end is not None and not errors:
                dist, _ = bfs_distances(arr, start)
                if end not in dist:
                    errors.append(
                        "No path exists from start_point to end_point; "
                        "the maze is not connected between them."
                    )

        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "message": "Maze is valid." if valid else "; ".join(errors),
        }

    @staticmethod
    def _to_array(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("Maze matrix is None.")
            return None
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix
        if isinstance(maze_matrix, (list, tuple)):
            try:
                return np.array(maze_matrix)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Maze matrix cannot be converted to an array: {exc}")
                return None
        errors.append(
            f"Maze matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}."
        )
        return None

    @staticmethod
    def _check_structure(arr, errors):
        if arr.size == 0:
            errors.append("Maze matrix is empty.")
            return
        if arr.ndim != 2:
            errors.append(
                f"Incorrect maze shape {arr.shape}; the maze must be a 2-dimensional matrix."
            )
        if arr.dtype.kind not in "iu":
            errors.append(
                f"Incorrect data type {arr.dtype}; the maze must be an integer matrix "
                "(e.g. uint8 or int32)."
            )
            return
        bad = arr[(arr != 0) & (arr != 1)]
        if bad.size:
            sample = sorted(set(bad.tolist()))[:5]
            errors.append(
                f"Maze contains invalid values {sample}; only 0 (path) and 1 (wall) are allowed."
            )

    @staticmethod
    def _check_point(point, shape, name, errors):
        if point is None:
            return None
        try:
            return parse_point(point, shape, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
