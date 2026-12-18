"""Maze validation: format, value range, endpoints and connectivity checks."""

from config import PASSAGE
from maze_utils import (
    check_point,
    count_components,
    ensure_maze_array,
    open_cells_count,
    reachable,
)


class MazeValidator:
    """Validate maze matrices and optional endpoints."""

    @staticmethod
    def _result(errors, connected=False, details=None):
        return {
            "valid": not errors,
            "errors": list(errors),
            "error_message": "; ".join(errors),
            "connected": bool(connected),
            "details": details or {},
        }

    @staticmethod
    def _check_endpoint(maze, point, name, errors):
        if point is None:
            return None
        try:
            pt = check_point(maze, point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if maze[pt[0], pt[1]] != PASSAGE:
            errors.append(f"{name} {pt} is a wall")
            return None
        return pt

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Args:
            maze_matrix: Maze matrix (numpy.ndarray or list) with values 0 and 1.
            start_point: Optional starting [row, col].
            end_point: Optional ending [row, col].

        Returns:
            dict: valid (bool), errors (list of str), error_message (str),
            connected (bool), details (dict).
        """
        errors = []
        try:
            maze = ensure_maze_array(maze_matrix)
        except ValueError as exc:
            errors.append(str(exc))
            return self._result(errors)

        open_count = open_cells_count(maze)
        details = {
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "open_cells": open_count,
            "wall_cells": int(maze.size - open_count),
        }
        if open_count == 0:
            errors.append("maze contains no open passages")

        components = count_components(maze)
        details["components"] = components
        if components > 1:
            errors.append(
                f"maze is disconnected: open cells form {components} separate regions"
            )
        connected = components == 1

        start = self._check_endpoint(maze, start_point, "start_point", errors)
        end = self._check_endpoint(maze, end_point, "end_point", errors)
        if start is not None and end is not None:
            details["start_reachable_end"] = reachable(maze, start, end)
            if not details["start_reachable_end"]:
                errors.append(f"no path exists from start_point {start} to end_point {end}")

        return self._result(errors, connected=connected, details=details)
