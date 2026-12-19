"""Maze format and reachability validation."""

from collections import deque

import numpy as np

from algorithms.grid_utils import parse_point, passable_neighbors
from config import PATH


class MazeValidator:
    """Validates maze matrices and optional start/end reachability."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            - input is a numpy.ndarray (incorrect data types are reported)
            - non-empty and 2-dimensional (incorrect shapes are reported)
            - integer or boolean dtype
            - all values are 0 or 1
            - start/end points (if given) are in bounds and open
            - end is reachable from start (if both given)

        Returns:
            dict with valid (bool), errors (list of str) and message (str).
        """
        errors = []

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: maze_matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            )
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._result(errors)
        if maze_matrix.ndim != 2:
            errors.append(
                f"incorrect shape {maze_matrix.shape}: maze_matrix must be 2-dimensional"
            )
            return self._result(errors)

        dtype = maze_matrix.dtype
        if not (np.issubdtype(dtype, np.integer) or np.issubdtype(dtype, np.bool_)):
            errors.append(
                f"incorrect data type {dtype}: expected an integer or boolean dtype"
            )
            return self._result(errors)

        invalid_count = int(np.sum(~((maze_matrix == 0) | (maze_matrix == 1))))
        if invalid_count:
            errors.append(
                f"maze_matrix contains {invalid_count} value(s) other than 0 and 1"
            )
            return self._result(errors)

        start = end = None
        if start_point is not None:
            try:
                start = parse_point(start_point, maze_matrix.shape, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        if end_point is not None:
            try:
                end = parse_point(end_point, maze_matrix.shape, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))

        if start is not None and maze_matrix[start] != PATH:
            errors.append(f"start point {list(start)} is a wall")
            start = None
        if end is not None and maze_matrix[end] != PATH:
            errors.append(f"end point {list(end)} is a wall")
            end = None

        if start is not None and end is not None and not errors:
            if not self._reachable(maze_matrix, start, end):
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )
        return self._result(errors)

    @staticmethod
    def _reachable(maze, start, end):
        seen = {start}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            if node == end:
                return True
            for neighbour in passable_neighbors(maze, node):
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append(neighbour)
        return False

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "errors": list(errors),
            "message": "Maze is valid." if not errors else "; ".join(errors),
        }
