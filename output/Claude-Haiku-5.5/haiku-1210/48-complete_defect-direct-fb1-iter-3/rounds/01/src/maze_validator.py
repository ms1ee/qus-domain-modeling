"""Maze matrix, endpoint and connectivity validation."""

import numpy as np

from algorithms.common import count_components, flood_fill, to_point
from config import PATH


def coerce_matrix(maze_matrix):
    """Convert input into a numpy array.

    Returns:
        Tuple (matrix_or_None, errors_list).
    """
    if maze_matrix is None:
        return None, ["maze matrix is None"]
    if isinstance(maze_matrix, (str, bytes)):
        return None, ["maze matrix must be an array of numbers, got a string"]
    try:
        matrix = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        return None, [f"maze matrix cannot be converted to a numeric array: {exc}"]
    return matrix, []


def matrix_errors(matrix):
    """Return a list of format errors for a maze matrix (empty if valid)."""
    if not isinstance(matrix, np.ndarray):
        return [f"maze matrix must be a numpy.ndarray, got {type(matrix).__name__}"]
    if matrix.size == 0:
        return ["maze matrix is empty"]
    if matrix.ndim != 2:
        return [f"maze matrix must be two-dimensional, got {matrix.ndim} dimension(s)"]
    if matrix.dtype.kind not in "biuf":
        return [f"maze matrix must contain numeric values, got dtype {matrix.dtype}"]
    if matrix.dtype.kind == "f" and not np.all(np.isfinite(matrix)):
        return ["maze matrix contains non-finite values (NaN or inf)"]
    invalid = ~np.isin(matrix, [0, 1])
    if np.any(invalid):
        sample = np.unique(matrix[invalid])[:5].tolist()
        return [
            "maze matrix values must be 0 (path) or 1 (wall), "
            f"found invalid values {sample}"
        ]
    return []


def to_binary_matrix(maze_matrix):
    """Return a validated uint8 copy of the maze matrix.

    Raises:
        ValueError: with a descriptive message when the matrix is invalid.
    """
    matrix, errors = coerce_matrix(maze_matrix)
    if not errors:
        errors = matrix_errors(matrix)
    if errors:
        raise ValueError("; ".join(errors))
    return matrix.astype(np.uint8)


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    @staticmethod
    def _check_points(matrix, start_point, end_point):
        points = {}
        errors = []
        rows, cols = matrix.shape
        for name, value in (("start", start_point), ("end", end_point)):
            if value is None:
                continue
            try:
                point = to_point(value)
            except TypeError as exc:
                errors.append(f"{name} point is invalid: {exc}")
                continue
            r, c = point
            if not (0 <= r < rows and 0 <= c < cols):
                errors.append(
                    f"{name} point {list(point)} is out of bounds for maze of shape "
                    f"{rows}x{cols}"
                )
                continue
            if matrix[r, c] != PATH:
                errors.append(f"{name} point {list(point)} lies on a wall cell")
                continue
            points[name] = point
        return points, errors

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "errors": list(errors),
            "message": "OK" if not errors else "; ".join(errors),
        }

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate format, optional endpoints and connectivity.

        Checks performed:
          - matrix is a non-empty 2-D numeric array with values only 0 and 1
          - start/end (if given) are in bounds and on open cells
          - all open cells form one connected region
          - start can reach end (if both are given)

        Returns:
            dict with keys valid (bool), errors (list of str), message (str).
        """
        matrix, errors = coerce_matrix(maze_matrix)
        if not errors:
            errors = matrix_errors(matrix)
        if not errors:
            points, point_errors = self._check_points(matrix, start_point, end_point)
            errors.extend(point_errors)
            components = count_components(matrix)
            if components == 0:
                errors.append("maze has no open (path) cells")
            elif components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions"
                )
            if "start" in points and "end" in points:
                if points["end"] not in flood_fill(matrix, points["start"]):
                    errors.append("no path connects the start point to the end point")
        return self._result(errors)

    def validate_for_search(self, maze_matrix, start_point, end_point):
        """Validate what a pathfinder needs: format and both endpoints.

        Global connectivity is not required here; an unreachable end point is
        reported by the search itself.
        """
        matrix, errors = coerce_matrix(maze_matrix)
        if not errors:
            errors = matrix_errors(matrix)
        if not errors:
            if start_point is None:
                errors.append("start point is required")
            if end_point is None:
                errors.append("end point is required")
            _, point_errors = self._check_points(matrix, start_point, end_point)
            errors.extend(point_errors)
        return self._result(errors)
