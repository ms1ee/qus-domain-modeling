"""Maze validation: format, values, endpoints and connectivity checks."""

import numpy as np

from maze_utils import count_components, normalize_point


class MazeValidator:
    """Validates maze matrices and optional endpoints.

    strict_mode: when True, endpoints must be open path cells.
    """

    def __init__(self, strict_mode=True):
        self.strict_mode = bool(strict_mode)
        self.last_result = None

    def _convert(self, maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze_matrix must not be None")
            return None
        if isinstance(maze_matrix, (str, bytes, dict)):
            errors.append("maze_matrix must be a numpy.ndarray or nested list of numbers")
            return None
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            errors.append(f"maze_matrix cannot be converted to an array: {exc}")
            return None
        if arr.size == 0:
            errors.append("maze_matrix is empty")
            return None
        if arr.dtype == object or not (np.issubdtype(arr.dtype, np.number)
                                       or arr.dtype == np.bool_):
            errors.append("maze_matrix contains non-numeric values (incorrect data type)")
            return None
        if arr.ndim != 2:
            errors.append(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
            return None
        bad = ~np.isin(arr, (0, 1))
        if bad.any():
            errors.append(
                f"maze_matrix contains {int(bad.sum())} value(s) other than 0 (path) and 1 (wall)")
            return None
        return arr

    def _check_connectivity(self, arr, errors):
        if not np.any(arr == 0):
            errors.append("maze has no open cells (path)")
            return
        components = count_components(arr)
        if components > 1:
            errors.append(
                f"maze is disconnected: found {components} separate open regions")

    def _check_points(self, arr, start_point, end_point, errors):
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = normalize_point(point, arr.shape, name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if self.strict_mode and arr[coord] != 0:
                errors.append(f"{name} {list(coord)} is a wall, not a path cell")

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys valid (bool), error_messages (list of str)
        and error (first message or None).
        """
        errors = []
        arr = self._convert(maze_matrix, errors)
        if arr is not None:
            self._check_connectivity(arr, errors)
            self._check_points(arr, start_point, end_point, errors)

        result = {
            "valid": not errors,
            "error_messages": errors,
            "error": errors[0] if errors else None,
        }
        self.last_result = result
        return result
