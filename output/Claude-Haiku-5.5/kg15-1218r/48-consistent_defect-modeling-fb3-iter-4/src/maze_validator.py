"""Maze format validation."""

import numpy as np

from algorithms.common import (bfs_distances, is_integer_dtype,
                               normalize_point)


class MazeValidator:
    """Checks maze matrices for format errors and optional reachability."""

    def __init__(self, check_value_range_only=False):
        self.check_value_range_only = check_value_range_only

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix.

        Args:
            maze_matrix: candidate maze.
            start_point: optional [row, col]; enables reachability checks.
            end_point: optional [row, col]; enables reachability checks.

        Returns:
            dict with valid (bool), errors (list[str]) and error_messages (same list).
        """
        errors = []
        if maze_matrix is None:
            errors.append("maze matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append("incorrect data type: expected numpy.ndarray, got "
                          f"{type(maze_matrix).__name__}")
        elif maze_matrix.size == 0:
            errors.append("maze matrix is empty")
        else:
            numeric = (np.issubdtype(maze_matrix.dtype, np.number)
                       or maze_matrix.dtype == np.bool_)
            if not numeric:
                errors.append(f"incorrect data type {maze_matrix.dtype}: "
                              "maze must contain numeric values")
            else:
                invalid = np.unique(maze_matrix[(maze_matrix != 0) & (maze_matrix != 1)])
                if invalid.size:
                    errors.append("matrix contains non-0/non-1 values: "
                                  f"{invalid[:5].tolist()}")
            if not self.check_value_range_only:
                if numeric and not is_integer_dtype(maze_matrix.dtype):
                    errors.append(f"incorrect data type {maze_matrix.dtype}: "
                                  "maze must use an integer or bool dtype")
                if maze_matrix.ndim != 2:
                    errors.append(f"incorrect shape {maze_matrix.shape}: "
                                  "maze must be 2-dimensional")

            if (not errors and (start_point is not None or end_point is not None)):
                errors.extend(self._check_endpoints(maze_matrix, start_point, end_point))

        return {"valid": not errors, "errors": errors, "error_messages": errors}

    def _check_endpoints(self, maze, start_point, end_point):
        problems = []
        if start_point is None or end_point is None:
            return problems
        rows, cols = maze.shape
        try:
            start = normalize_point(start_point, rows, cols, "start_point")
            end = normalize_point(end_point, rows, cols, "end_point")
        except ValueError as exc:
            return [str(exc)]
        if maze[start] != 0:
            problems.append(f"start point {list(start)} is a wall")
        if maze[end] != 0:
            problems.append(f"end point {list(end)} is a wall")
        if problems:
            return problems
        dist = bfs_distances(maze, start)
        if dist[end] < 0:
            problems.append(
                f"end point {list(end)} is unreachable from start point {list(start)}; "
                "the maze is disconnected")
        return problems
