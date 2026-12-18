"""Maze validation utilities."""

import numpy as np

from grid_utils import (
    OPEN_VALUE,
    WALL_VALUE,
    in_bounds,
    open_component_count,
    reachable_cells,
    to_point,
    validate_maze_array,
)


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Format rules: the maze must be a numpy.ndarray of integer dtype, 2-D,
        non-empty, with values only 0 (open) or 1 (wall). When both start_point
        and end_point are supplied, their connectivity is also checked. When
        neither is supplied, overall connectivity is reported in ``connected``
        as information only.

        Returns:
            dict with:
                valid (bool), errors (list[str]), error (str or None),
                error_message (str), connected (bool or None), shape (list or None).
        """
        errors = []
        result = {"valid": False, "errors": errors, "error": None, "error_message": "",
                  "connected": None, "shape": None}

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"invalid maze format: maze matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}")
            return self._finish(result)
        if maze_matrix.dtype.kind not in "iu":
            errors.append(
                f"invalid data type: maze matrix must have an integer dtype (uint8), "
                f"got {maze_matrix.dtype}")
            return self._finish(result)

        try:
            maze = validate_maze_array(maze_matrix)
        except Exception as exc:  # format/value-range problems are reported, never raised
            errors.append(str(exc))
            return self._finish(result)

        result["shape"] = [int(maze.shape[0]), int(maze.shape[1])]
        if not np.any(maze == OPEN_VALUE):
            errors.append("maze contains no open cells")

        start = self._check_point(maze, start_point, "start_point", errors)
        end = self._check_point(maze, end_point, "end_point", errors)

        if start_point is not None and end_point is not None:
            if start is not None and end is not None:
                connected = end in reachable_cells(maze, start)
                result["connected"] = connected
                if not connected:
                    errors.append(
                        f"no path connects start_point {list(start)} to end_point "
                        f"{list(end)}: maze is disconnected")
        elif start_point is None and end_point is None:
            result["connected"] = open_component_count(maze) <= 1
        return self._finish(result)

    @staticmethod
    def _check_point(maze, point, name, errors):
        if point is None:
            return None
        try:
            p = to_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if not in_bounds(maze.shape, p):
            errors.append(
                f"{name} {list(p)} is out of bounds for maze of shape {maze.shape}")
            return None
        if maze[p] == WALL_VALUE:
            errors.append(f"{name} {list(p)} is a wall cell")
            return None
        return p

    @staticmethod
    def _finish(result):
        result["valid"] = len(result["errors"]) == 0
        result["error"] = result["errors"][0] if result["errors"] else None
        result["error_message"] = "; ".join(result["errors"])
        return result
