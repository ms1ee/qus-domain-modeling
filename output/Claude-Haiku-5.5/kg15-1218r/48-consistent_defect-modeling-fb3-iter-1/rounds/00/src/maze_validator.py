"""Maze format and reachability validation."""

import numpy as np

from algorithms.common import flood_fill, parse_point


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks: ndarray type, non-empty, 2D shape, integer dtype, values only
        0/1, start/end within bounds and on path cells, and start-to-end
        reachability when both points are supplied.

        Returns:
            dict with keys: valid (bool), error_messages (list[str]).
        """
        errors = []
        try:
            self._check_matrix(maze_matrix, errors)
            if not errors and (start_point is not None or end_point is not None):
                self._check_points(maze_matrix, start_point, end_point, errors)
        except Exception as exc:  # validation must never crash the caller
            errors.append(f"unexpected validation failure: {exc}")
        return {"valid": len(errors) == 0, "error_messages": errors}

    @staticmethod
    def _check_matrix(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze matrix is None; a numpy.ndarray is required")
            return
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"incorrect data type: expected numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return
        if maze_matrix.size == 0:
            errors.append("maze matrix is empty")
            return
        if maze_matrix.ndim != 2:
            errors.append(
                f"incorrect shape {maze_matrix.shape}: maze must be two-dimensional"
            )
        if maze_matrix.dtype.kind not in ("i", "u", "f", "b"):
            errors.append(
                f"incorrect data type {maze_matrix.dtype}: expected integer values (uint8)"
            )
            return
        invalid = maze_matrix[~np.isin(maze_matrix, (0, 1))]
        if invalid.size > 0:
            bad_values = np.unique(invalid)[:10].tolist()
            errors.append(
                f"maze contains invalid values {bad_values}; only 0 (path) and 1 (wall) are allowed"
            )

    @staticmethod
    def _check_points(maze_matrix, start_point, end_point, errors):
        try:
            start = parse_point(start_point, maze_matrix.shape, "start_point") \
                if start_point is not None else None
        except ValueError as exc:
            errors.append(str(exc))
            start = None
        try:
            end = parse_point(end_point, maze_matrix.shape, "end_point") \
                if end_point is not None else None
        except ValueError as exc:
            errors.append(str(exc))
            end = None

        if start is not None and maze_matrix[start] != 0:
            errors.append(f"start point {list(start)} is a wall cell")
            start = None
        if end is not None and maze_matrix[end] != 0:
            errors.append(f"end point {list(end)} is a wall cell")
            end = None

        if start is not None and end is not None:
            reachable = flood_fill(maze_matrix, start)
            if end not in reachable:
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}; "
                    f"the maze is disconnected"
                )
