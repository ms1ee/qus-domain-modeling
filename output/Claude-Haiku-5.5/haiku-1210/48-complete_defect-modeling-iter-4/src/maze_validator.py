"""Maze matrix and endpoint validation."""

import numpy as np

from maze_utils import (OPEN, count_components, is_reachable, parse_point,
                        validate_maze_matrix)


class MazeValidator:
    """Validate maze matrices and optional start/end points.

    Attributes:
        allowed_values: set of permitted matrix values.
    """

    def __init__(self):
        self.allowed_values = {0, 1}

    @staticmethod
    def _result(errors):
        return {"valid": not errors, "error_messages": list(errors)}

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            * matrix is non-empty, 2-D, numeric and contains only 0/1;
            * the maze has at least one open cell;
            * start/end (if given) are in bounds and open;
            * if start and end are given they must be connected; otherwise all
              open cells must form a single connected region.

        Returns:
            dict with keys valid (bool) and error_messages (list of str).
        """
        arr, error = validate_maze_matrix(maze_matrix)
        if error:
            return self._result([error])
        if not np.any(arr == OPEN):
            return self._result(["Maze contains no open cells (value 0)."])

        errors = []
        start = end = None
        if start_point is not None:
            start, error = parse_point(start_point, arr.shape, "Start point")
            if error:
                errors.append(error)
            elif arr[start] != OPEN:
                errors.append(f"Start point {list(start)} is a wall.")
        if end_point is not None:
            end, error = parse_point(end_point, arr.shape, "End point")
            if error:
                errors.append(error)
            elif arr[end] != OPEN:
                errors.append(f"End point {list(end)} is a wall.")
        if errors:
            return self._result(errors)

        if start is None and end is None:
            components = count_components(arr)
            if components > 1:
                errors.append(f"Maze is disconnected: found {components} separate open regions.")
        elif start is not None and end is not None:
            if not is_reachable(arr, start, end):
                errors.append(f"No path connects start {list(start)} to end {list(end)}.")
        return self._result(errors)
