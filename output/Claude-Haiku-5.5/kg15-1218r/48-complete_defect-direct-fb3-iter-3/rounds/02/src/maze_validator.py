"""Maze matrix, coordinate and connectivity validation."""

import numpy as np

from algorithms.common import count_components, flood_fill, is_int_value, to_point
from config import PATH


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates.

    A maze is invalid if its matrix format is wrong (non-numeric, floating-point,
    empty, not two-dimensional, values other than 0/1), if a given point is
    malformed, out of bounds or on a wall, if the maze is disconnected, or if
    start and end are not reachable from each other.
    """

    def _check_matrix(self, maze_matrix):
        """Return (uint8 grid or None, list of error messages)."""
        if maze_matrix is None:
            return None, ["maze matrix is None; expected a numpy.ndarray with integer 0/1 values"]
        if isinstance(maze_matrix, (str, bytes, dict, set, float, int)) or not isinstance(
            maze_matrix, (np.ndarray, list, tuple)
        ):
            return None, [
                f"incorrect data type: maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            ]
        try:
            array = np.asarray(maze_matrix)
        except Exception as exc:  # ragged or otherwise unconvertible input
            return None, [f"maze matrix cannot be converted to an array: {exc}"]
        if array.size == 0:
            return None, ["maze matrix is empty"]
        if array.ndim != 2:
            return None, [f"maze matrix must be two-dimensional, got {array.ndim} dimension(s)"]
        if array.dtype == object or not (
            np.issubdtype(array.dtype, np.integer) or array.dtype == np.bool_
        ):
            return None, [
                f"incorrect data type: maze matrix must contain integer 0/1 values, got dtype {array.dtype}"
            ]
        invalid = [value for value in np.unique(array).tolist() if value not in (0, 1)]
        if invalid:
            return None, [
                f"maze matrix values must be 0 (path) or 1 (wall); invalid values found: {invalid[:5]}"
            ]
        return array.astype(np.uint8), []

    def _check_point(self, name, point, grid):
        """Return ((row, col) or None, list of error messages) for a coordinate."""
        try:
            row, col = to_point(point, name)
        except ValueError as exc:
            return None, [str(exc)]
        rows, cols = grid.shape
        if not (0 <= row < rows and 0 <= col < cols):
            return None, [f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"]
        if grid[row, col] != PATH:
            return None, [f"{name} {[row, col]} is a wall cell"]
        return (row, col), []

    @staticmethod
    def _result(errors, **extra):
        result = {
            "valid": not errors,
            "errors": errors,
            "error_messages": list(errors),
            "message": "Validation passed" if not errors else "; ".join(errors),
        }
        result.update(extra)
        return result

    def _run(self, maze_matrix, start_point, end_point, require_connected):
        grid, errors = self._check_matrix(maze_matrix)
        connected = None
        start = end = None
        if grid is not None:
            if not np.any(grid == PATH):
                errors.append("maze has no open (path) cells")
            else:
                components = count_components(grid)
                connected = components == 1
                if not connected and require_connected:
                    errors.append(f"maze is disconnected: found {components} separate open regions")
            if start_point is not None:
                start, point_errors = self._check_point("start_point", start_point, grid)
                errors.extend(point_errors)
            if end_point is not None:
                end, point_errors = self._check_point("end_point", end_point, grid)
                errors.extend(point_errors)
            if start is not None and end is not None:
                if end not in flood_fill(grid, start):
                    errors.append(f"no path exists between start {list(start)} and end {list(end)}")
        return self._result(
            errors,
            connected=connected,
            start_point=list(start) if start is not None else None,
            end_point=list(end) if end is not None else None,
        )

    def validate_format(self, maze_matrix):
        """Check only the matrix format (shape, dtype and 0/1 value range)."""
        _, errors = self._check_matrix(maze_matrix)
        return self._result(errors)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Full validation: format, optional points and global connectivity.

        Returns a dict with keys: valid (bool), errors (list[str]),
        error_messages (list[str]), message (str), connected (bool or None),
        start_point, end_point.
        """
        return self._run(maze_matrix, start_point, end_point, require_connected=True)

    def validate_for_search(self, maze_matrix, start_point=None, end_point=None):
        """Validation used before pathfinding: format, points and start-end reachability."""
        return self._run(maze_matrix, start_point, end_point, require_connected=False)

    @staticmethod
    def is_int_coordinate(value):
        """Return True if a single coordinate value is an integer."""
        return is_int_value(value)
