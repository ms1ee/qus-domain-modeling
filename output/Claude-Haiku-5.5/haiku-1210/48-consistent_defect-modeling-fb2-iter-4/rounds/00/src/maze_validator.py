"""Maze format and reachability validation."""

from collections import deque

import numpy as np

from algorithms.common import PATH_VALUE, open_neighbors, to_point


class MazeValidator:
    """Validate maze matrices and optional start/end points.

    Detects non-0/1 values, wrong data types, wrong shapes, invalid or wall
    endpoints, and endpoints that are not connected.
    """

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with keys valid (bool), is_valid (bool) and
            error_messages (list[str]).
        """
        errors = []
        array = None
        if maze_matrix is None:
            errors.append("maze_matrix must not be None")
        elif not isinstance(maze_matrix, (np.ndarray, list, tuple)):
            errors.append(
                "maze_matrix must be a numpy.ndarray or list, got "
                f"{type(maze_matrix).__name__}"
            )
        else:
            try:
                array = np.asarray(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"maze_matrix cannot be converted to an array: {exc}")

        matrix_ok = False
        if array is not None:
            if array.size == 0:
                errors.append("maze_matrix is empty")
            if array.ndim != 2:
                errors.append(
                    f"incorrect shape {array.shape}: maze_matrix must be 2-dimensional"
                )
            numeric = np.issubdtype(array.dtype, np.integer) or np.issubdtype(
                array.dtype, np.bool_
            )
            if array.size and not numeric:
                errors.append(
                    f"incorrect data type {array.dtype}: maze_matrix must contain integer values"
                )
            elif array.size and numeric:
                invalid = np.logical_and(array != 0, array != 1)
                count = int(np.count_nonzero(invalid))
                if count:
                    sample = array[invalid].ravel()[:3].tolist()
                    errors.append(
                        f"{count} value(s) other than 0 and 1 found (e.g. {sample})"
                    )
                else:
                    matrix_ok = array.ndim == 2

        if matrix_ok:
            start = self._check_point(array, start_point, "start_point", errors)
            end = self._check_point(array, end_point, "end_point", errors)
            if (
                start is not None
                and end is not None
                and not errors
                and not self._is_reachable(array, start, end)
            ):
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}"
                )

        return {
            "valid": not errors,
            "is_valid": not errors,
            "error_messages": errors,
        }

    @staticmethod
    def _check_point(array, point, name, errors):
        """Validate an optional point. Return a tuple or None."""
        if point is None:
            return None
        try:
            coords = to_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        rows, cols = array.shape
        if not (0 <= coords[0] < rows and 0 <= coords[1] < cols):
            errors.append(
                f"{name} {coords} is out of bounds for a {rows}x{cols} maze"
            )
            return None
        if array[coords[0], coords[1]] != PATH_VALUE:
            errors.append(f"{name} {coords} is a wall cell")
            return None
        return (coords[0], coords[1])

    @staticmethod
    def _is_reachable(array, start, end):
        """Return True when end is reachable from start over path cells."""
        visited = {start}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == end:
                return True
            for neighbor in open_neighbors(array, current):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        return False
