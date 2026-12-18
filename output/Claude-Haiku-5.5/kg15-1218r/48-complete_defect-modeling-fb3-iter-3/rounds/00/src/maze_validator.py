"""Maze format and connectivity validation."""
import numpy as np

from algorithms.common import (
    count_components,
    reachable_cells,
    to_maze_array,
    to_point,
)


class MazeValidator:
    """Validates maze matrices and optional endpoints."""

    def __init__(self, check_connectivity=True):
        """Create a validator.

        Args:
            check_connectivity: If True, verify reachability of open cells.
        """
        self.check_connectivity = bool(check_connectivity)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional endpoints.

        Returns:
            Dict with keys valid (bool), error_messages (list of str),
            rows, columns and shape. Never raises for invalid input.
        """
        try:
            arr = to_maze_array(maze_matrix)
        except ValueError as exc:
            return self._result(False, [str(exc)], None)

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
        if end_point is not None:
            try:
                end = to_point(end_point, shape, "end_point")
                if arr[end] == 1:
                    errors.append(f"end_point {list(end)} is a wall")
            except ValueError as exc:
                errors.append(str(exc))

        if self.check_connectivity and not errors:
            if start is not None and end is not None:
                if end not in reachable_cells(arr, start):
                    errors.append(
                        f"end_point {list(end)} is unreachable from start_point {list(start)}"
                    )
            elif start is not None:
                regions = count_components(arr)
                if regions > 1:
                    errors.append(f"maze is disconnected: {regions} separate open regions")
            else:
                regions = count_components(arr)
                if regions > 1:
                    errors.append(f"maze is disconnected: {regions} separate open regions")

        return self._result(not errors, errors, shape)

    @staticmethod
    def _result(valid, errors, shape):
        return {
            "valid": bool(valid),
            "error_messages": list(errors),
            "rows": int(shape[0]) if shape else None,
            "columns": int(shape[1]) if shape else None,
            "shape": [int(shape[0]), int(shape[1])] if shape else None,
        }
