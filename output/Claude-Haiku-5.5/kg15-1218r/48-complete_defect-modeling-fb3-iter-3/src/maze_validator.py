"""Maze format and connectivity validation.

By default, ``valid`` reflects format checks (container type, dimensions,
integer data type, value range 0/1, endpoint bounds and wall status).
Connectivity is reported in the ``connected`` key and, when
``check_connectivity`` is enabled, also affects ``valid``.
"""
import numpy as np

from algorithms.common import (
    count_components,
    reachable_cells,
    to_maze_array,
    to_point,
)


class MazeValidator:
    """Validates maze matrices and optional endpoints."""

    def __init__(self, check_connectivity=False):
        """Create a validator.

        Args:
            check_connectivity: If True, a disconnected maze (or an end point
                unreachable from the start point) makes the result invalid.
                Connectivity is always reported in the ``connected`` key.
        """
        self.check_connectivity = bool(check_connectivity)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional endpoints.

        Returns:
            Dict with keys valid (bool), error_messages (list of str),
            connected (bool or None), rows, columns and shape. Never raises
            for invalid input.
        """
        dtype_error = self._check_data_type(maze_matrix)
        if dtype_error is not None:
            return self._result(False, [dtype_error], None, None)

        try:
            arr = to_maze_array(maze_matrix)
        except ValueError as exc:
            return self._result(False, [str(exc)], None, None)

        errors = []
        shape = arr.shape
        if not np.any(arr == 0):
            errors.append("maze contains no open cells")

        start = end = None
        if start_point is not None:
            try:
                start = to_point(start_point, shape, "start_point")
                if arr[start] == 1:
                    errors.append(f"start_point {list(start)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))
                start = None
        if end_point is not None:
            try:
                end = to_point(end_point, shape, "end_point")
                if arr[end] == 1:
                    errors.append(f"end_point {list(end)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))
                end = None

        connected, conn_errors = self._connectivity(arr, start, end, errors)
        if self.check_connectivity:
            errors.extend(conn_errors)
        return self._result(not errors, errors, connected, shape)

    @staticmethod
    def _check_data_type(maze_matrix):
        """Return an error message if the input has a non-integer data type."""
        if maze_matrix is None:
            return None
        try:
            raw = np.asarray(maze_matrix)
        except (ValueError, TypeError):
            return None  # reported by to_maze_array with a precise message
        if raw.dtype.kind in "fc":
            return (
                f"incorrect data type {raw.dtype}: maze_matrix must contain "
                "integer values 0 (open) or 1 (wall), not floating-point numbers"
            )
        return None

    @staticmethod
    def _connectivity(arr, start, end, prior_errors):
        """Return (connected, messages) for the open cells of the maze."""
        if prior_errors or not np.any(arr == 0):
            return None, []
        if start is not None and end is not None:
            if end in reachable_cells(arr, start):
                return True, []
            return False, [
                f"end_point {list(end)} is unreachable from start_point {list(start)}"
            ]
        regions = count_components(arr)
        if regions == 1:
            return True, []
        return False, [f"maze is disconnected: {regions} separate open regions"]

    @staticmethod
    def _result(valid, errors, connected, shape):
        return {
            "valid": bool(valid),
            "error_messages": list(errors),
            "connected": connected,
            "rows": int(shape[0]) if shape else None,
            "columns": int(shape[1]) if shape else None,
            "shape": [int(shape[0]), int(shape[1])] if shape else None,
        }
