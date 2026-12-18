"""Maze format and reachability validation."""

import numpy as np

from algorithms.common import check_point, flood_fill
from config import PATH_VALUE, WALL_VALUE


class MazeValidator:
    """Checks maze matrices for format errors and start/end reachability."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix.

        Returns a dict with valid (bool), is_valid (bool, same value) and
        error_messages (list of str). Start and end points are optional;
        when given they must be open cells, and when both are given the end
        must be reachable from the start.
        """
        errors = []
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._result(errors)

        if maze_matrix.ndim != 2:
            errors.append(
                f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
            )
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")

        dtype = maze_matrix.dtype
        dtype_ok = np.issubdtype(dtype, np.integer) or dtype == np.bool_
        if not dtype_ok:
            errors.append(f"maze_matrix must have an integer data type, got {dtype}")

        values_ok = False
        if maze_matrix.size > 0 and dtype_ok:
            invalid = ~np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE))
            if invalid.any():
                bad = maze_matrix[invalid]
                errors.append(
                    f"maze_matrix contains {int(invalid.sum())} value(s) other than 0 and 1 "
                    f"(e.g. {bad.flat[0]})"
                )
            else:
                values_ok = True

        structure_ok = maze_matrix.ndim == 2 and maze_matrix.size > 0 and dtype_ok and values_ok
        if not structure_ok:
            return self._result(errors)

        rows, cols = maze_matrix.shape
        open_mask = maze_matrix == PATH_VALUE
        points = {}
        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                points[name] = check_point(point, rows, cols, name)
            except ValueError as exc:
                errors.append(str(exc))

        for name, point in points.items():
            if not open_mask[point[0], point[1]]:
                errors.append(f"{name} {point} is on a wall")

        if len(points) == 2 and "start_point" in points and "end_point" in points:
            s = points["start_point"]
            e = points["end_point"]
            if open_mask[s[0], s[1]] and open_mask[e[0], e[1]]:
                reachable = flood_fill(open_mask, (s[0], s[1]))
                if (e[0], e[1]) not in reachable:
                    errors.append(
                        f"end_point {e} is not reachable from start_point {s} (maze is disconnected)"
                    )

        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "is_valid": not errors,
            "error_messages": list(errors),
        }
