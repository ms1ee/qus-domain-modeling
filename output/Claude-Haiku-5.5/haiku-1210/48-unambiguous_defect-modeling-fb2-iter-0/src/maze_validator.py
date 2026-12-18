"""Maze validation: format, endpoints and connectivity checks."""

import numpy as np

from config import PATH_VALUE, WALL_VALUE
from utils.grid import (bfs_distances, count_open_regions, in_bounds, parse_point,
                        to_maze_array)


class MazeValidator:
    """Checks maze matrices and optional endpoints."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        The maze must be a 2-D numpy.ndarray with an integer dtype whose values
        are only 0 (path) or 1 (wall).

        Args:
            maze_matrix: Candidate maze.
            start_point: Optional [row, column] start coordinate.
            end_point: Optional [row, column] end coordinate.

        Returns:
            dict with valid (bool), is_valid (bool, same value), errors (list of
            str), error_messages (same list), and message (str summary).
        """
        errors = []
        try:
            self._check(maze_matrix, start_point, end_point, errors)
        except Exception as exc:  # keep the program alive on unexpected failures
            errors.append(f"unexpected validation error: {exc}")
        valid = not errors
        return {
            "valid": valid,
            "is_valid": valid,
            "errors": errors,
            "error_messages": list(errors),
            "message": "maze is valid" if valid else "; ".join(errors),
        }

    def is_connected(self, maze_matrix):
        """Return True when all open cells form a single connected region."""
        arr, error = to_maze_array(maze_matrix)
        if error or not np.any(arr == PATH_VALUE):
            return False
        return count_open_regions(arr) == 1

    @staticmethod
    def _check(maze_matrix, start_point, end_point, errors):
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
            return
        if maze_matrix.size == 0:
            errors.append("maze matrix is empty")
            return
        if maze_matrix.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)")
            return
        if maze_matrix.dtype.kind not in "iu":
            errors.append(
                f"maze matrix must have an integer dtype, got '{maze_matrix.dtype}'")
            return

        arr, error = to_maze_array(maze_matrix)
        if error:
            errors.append(error)
            return
        rows, cols = arr.shape

        points = {}
        for point, name in ((start_point, "start_point"), (end_point, "end_point")):
            if point is None:
                continue
            parsed, error = parse_point(point, name)
            if error:
                errors.append(error)
                continue
            if not in_bounds(parsed, arr.shape):
                errors.append(f"{name} {list(parsed)} is out of bounds for maze of shape ({rows}, {cols})")
            elif arr[parsed[0], parsed[1]] == WALL_VALUE:
                errors.append(f"{name} {list(parsed)} is a wall cell")
            else:
                points[name] = parsed

        if not np.any(arr == PATH_VALUE):
            errors.append("maze has no open (path) cells")
            return

        regions = count_open_regions(arr)
        if regions > 1:
            errors.append(f"maze is disconnected: found {regions} separate open regions")

        if "start_point" in points and "end_point" in points:
            distances = bfs_distances(arr, points["start_point"])
            if points["end_point"] not in distances:
                errors.append("end_point is not reachable from start_point")
