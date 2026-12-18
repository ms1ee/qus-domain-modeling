"""Maze validation: format, points, connectivity and reachability."""

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    check_maze_format,
    count_open_components,
    open_neighbors,
    parse_point,
)


def _reachable(grid, start, end):
    """Return True when end can be reached from start through open cells."""
    seen = {start}
    stack = [start]
    while stack:
        node = stack.pop()
        if node == end:
            return True
        for neighbour in open_neighbors(grid, node):
            if neighbour not in seen:
                seen.add(neighbour)
                stack.append(neighbour)
    return False


def _strict_format_error(maze_matrix):
    """Return an error message when maze_matrix is not a valid integer numpy.ndarray, else None."""
    if maze_matrix is None:
        return "maze_matrix must not be None"
    if not isinstance(maze_matrix, np.ndarray):
        return (
            "maze_matrix must be a numpy.ndarray, got "
            f"{type(maze_matrix).__name__}"
        )
    if maze_matrix.dtype.kind not in "biu":
        return (
            "maze_matrix must have an integer or boolean dtype (e.g. uint8), "
            f"got '{maze_matrix.dtype}'"
        )
    _, error = check_maze_format(maze_matrix)
    return error


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def check_format(self, maze_matrix):
        """Return a list of format error messages (empty when the format is valid)."""
        error = _strict_format_error(maze_matrix)
        return [error] if error else []

    def check_connectivity(self, maze_matrix):
        """Return True when all open cells form a single connected region."""
        if _strict_format_error(maze_matrix) is not None:
            return False
        arr, _ = check_maze_format(maze_matrix)
        return count_open_components(arr) == 1

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional endpoints.

        Returns dict with:
            valid (bool), is_valid (bool), errors (list[str]),
            error_messages (list[str]), components (int), connected (bool).
        """
        error = _strict_format_error(maze_matrix)
        if error:
            return self._result(False, [error], 0)
        arr = np.asarray(maze_matrix)

        errors = []
        rows, cols = arr.shape
        start = end = None

        if start_point is not None:
            try:
                start = parse_point(start_point, rows, cols, "start_point")
                if arr[start] != PATH_VALUE:
                    errors.append(f"start_point {list(start)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))
                start = None

        if end_point is not None:
            try:
                end = parse_point(end_point, rows, cols, "end_point")
                if arr[end] != PATH_VALUE:
                    errors.append(f"end_point {list(end)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))
                end = None

        components = count_open_components(arr)
        if components == 0:
            errors.append("maze contains no open cells (value 0)")
        elif components > 1:
            errors.append(f"maze is disconnected: found {components} separate open regions")

        if not errors and start is not None and end is not None:
            if not _reachable(arr.tolist(), start, end):
                errors.append("no path exists between start_point and end_point")

        return self._result(not errors, errors, components)

    @staticmethod
    def _result(valid, errors, components):
        return {
            "valid": bool(valid),
            "is_valid": bool(valid),
            "errors": list(errors),
            "error_messages": list(errors),
            "components": int(components),
            "connected": components == 1,
        }
