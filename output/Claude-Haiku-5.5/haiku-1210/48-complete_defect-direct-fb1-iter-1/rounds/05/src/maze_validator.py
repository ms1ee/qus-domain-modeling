"""Maze validation: format checks, endpoint checks and connectivity."""

import numpy as np

from algorithms.common import check_maze_matrix, open_neighbors, parse_point


def flood_fill(open_mask, start):
    """Return a bool mask of open cells reachable from start (inclusive)."""
    seen = np.zeros(open_mask.shape, dtype=bool)
    seen[start] = True
    stack = [start]
    while stack:
        row, col = stack.pop()
        for neighbor in open_neighbors(open_mask, row, col):
            if not seen[neighbor]:
                seen[neighbor] = True
                stack.append(neighbor)
    return seen


def count_components(maze_matrix):
    """Count separate connected regions of open cells (0 values)."""
    open_mask = np.asarray(maze_matrix) == 0
    remaining = open_mask.copy()
    components = 0
    while remaining.any():
        first = np.argwhere(remaining)[0]
        start = (int(first[0]), int(first[1]))
        region = flood_fill(open_mask, start)
        remaining &= ~region
        components += 1
    return components


def is_connected(maze_matrix):
    """Return True if all open cells form exactly one connected region."""
    if not np.any(np.asarray(maze_matrix) == 0):
        return False
    return count_components(maze_matrix) == 1


class MazeValidator:
    """Validates maze matrices and optional endpoints.

    Format problems (type, dimensions, dtype, values other than 0/1, invalid
    or wall endpoints) make the maze invalid. Connectivity is reported via the
    ``connected`` flag and ``warnings``; it is an error only when both
    endpoints are given and cannot reach each other.
    """

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys:
          valid (bool), errors (list[str]), warnings (list[str]),
          error_message (str), connected (bool or None).
        """
        error = check_maze_matrix(maze_matrix)
        if error is not None:
            return self._result(False, [error], [], None)

        errors = []
        warnings = []
        open_mask = maze_matrix == 0
        shape = maze_matrix.shape

        start = end = None
        if start_point is not None:
            start, err = parse_point(start_point, shape, "start_point")
            if err is not None:
                errors.append(err)
            elif not open_mask[start]:
                errors.append(f"start_point [{start[0]}, {start[1]}] is a wall")
                start = None
        if end_point is not None:
            end, err = parse_point(end_point, shape, "end_point")
            if err is not None:
                errors.append(err)
            elif not open_mask[end]:
                errors.append(f"end_point [{end[0]}, {end[1]}] is a wall")
                end = None

        if not open_mask.any():
            errors.append("maze has no open cells (all values are walls)")
            return self._result(False, errors, warnings, False)

        components = count_components(maze_matrix)
        connected = components == 1
        if components > 1:
            warnings.append(
                f"maze is disconnected: found {components} separate open regions"
            )

        if start is not None and end is not None:
            if not flood_fill(open_mask, start)[end]:
                errors.append(
                    f"no path exists between start_point {list(start)} and end_point {list(end)}"
                )

        return self._result(not errors, errors, warnings, connected)

    @staticmethod
    def _result(valid, errors, warnings, connected):
        return {
            "valid": bool(valid),
            "errors": list(errors),
            "warnings": list(warnings),
            "error_message": "; ".join(errors),
            "connected": connected if connected is None else bool(connected),
        }
