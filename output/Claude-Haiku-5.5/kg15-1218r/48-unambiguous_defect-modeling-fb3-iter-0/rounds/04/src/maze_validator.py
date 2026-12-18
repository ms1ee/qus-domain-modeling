"""Maze matrix and endpoint validation."""

import numpy as np

from algorithms.common import count_components, in_bounds, normalize_point, reachable_set


def _coerce_matrix(maze_matrix):
    """Convert the input to a numpy array.

    Returns (array, error_message). Exactly one of the two is None.
    """
    if maze_matrix is None:
        return None, "maze matrix is None"
    if isinstance(maze_matrix, (str, bytes)) or not isinstance(
        maze_matrix, (np.ndarray, list, tuple)
    ):
        return None, (
            "maze matrix must be a numpy.ndarray or list, "
            f"got {type(maze_matrix).__name__}"
        )
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        return None, f"maze matrix is malformed (rows have inconsistent shapes): {exc}"
    if arr.size == 0:
        return None, "maze matrix is empty"
    if arr.ndim != 2:
        return None, f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions"
    if arr.dtype.kind not in "biuf":
        return None, f"maze matrix contains non-numeric data of dtype {arr.dtype}"
    return arr, None


class MazeValidator:
    """Validates maze matrix format, endpoints and connectivity.

    Rules:
        - The matrix must be a non-empty, 2D, numeric array with values 0 or 1
          (format errors make the result invalid).
        - Endpoints (optional) must be integer [row, col] pairs inside the maze
          and must be open cells (errors).
        - Without endpoints and with check_connectivity=True, the open cells
          must form a single region (error).
        - With endpoints, unreachable end points are reported as warnings.

    Attributes:
        check_connectivity: enables the global connectivity check.
    """

    def __init__(self, check_connectivity=True):
        self.check_connectivity = bool(check_connectivity)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate the maze and optional endpoints.

        Returns dict with valid (bool), is_valid (bool), error_messages (list[str]),
        warnings (list[str]) and error (str or None).
        """
        errors = []
        warnings = []
        arr, error = _coerce_matrix(maze_matrix)
        if error is not None:
            errors.append(error)
            return self._result(errors, warnings)

        value_ok = True
        invalid_count = int((~np.isin(arr, (0, 1))).sum())
        if invalid_count:
            value_ok = False
            errors.append(
                f"maze matrix contains {invalid_count} value(s) other than 0 (path) or 1 (wall)"
            )

        maze = arr.astype(np.uint8)
        start = end = None
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = normalize_point(point, name)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not in_bounds(maze, coord[0], coord[1]):
                errors.append(
                    f"{name} {coord} is out of bounds for maze shape {maze.shape}"
                )
            elif value_ok and maze[coord[0], coord[1]] != 0:
                errors.append(f"{name} {coord} is a wall")
            elif name == "start_point":
                start = coord
            else:
                end = coord

        if value_ok:
            if start is not None and end is not None:
                if (end[0], end[1]) not in reachable_set(maze, start):
                    warnings.append(
                        f"end_point {end} is not reachable from start_point {start}"
                    )
            elif self.check_connectivity:
                regions = count_components(maze)
                if regions == 0:
                    errors.append("maze has no open cells (no path exists)")
                elif regions > 1:
                    errors.append(
                        f"maze is disconnected: found {regions} separate open regions"
                    )

        return self._result(errors, warnings)

    @staticmethod
    def _result(errors, warnings):
        valid = not errors
        return {
            "valid": valid,
            "is_valid": valid,
            "error_messages": errors,
            "warnings": warnings,
            "error": "; ".join(errors) if errors else None,
        }
