"""Maze format and connectivity validation.

Format checks (emptiness, dimensionality, data type, value range 0/1,
coordinate bounds) always apply. Connectivity is checked only when both a
start and an end point are supplied: they must lie in the same open region.
"""

from collections import deque

import numpy as np

from config import PATH
from algorithms.common import normalize_point, neighbors4


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed (in order):
            - data format: not None, convertible to an array, not empty, 2-D;
            - data type: integer or boolean values (the maze format is 0/1
              integers, stored as uint8); floating-point and non-numeric
              data are rejected;
            - value range: every value must be 0 (path) or 1 (wall);
            - start/end (when given): integer [row, column] pairs inside the
              maze bounds, located on open cells;
            - connectivity: when both start and end are given, they must be
              connected through open cells.

        Returns:
            dict with valid (bool), is_valid (bool, same value), errors
            (list of str) and error_messages (same list as errors).
        """
        if maze_matrix is None:
            return self._result(["format error: maze matrix is None"])
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            return self._result([f"format error: maze matrix cannot be converted to an array: {exc}"])
        if arr.size == 0:
            return self._result(["format error: maze matrix is empty"])
        if arr.ndim != 2:
            return self._result(
                [f"format error: maze matrix must be 2-D (rows x columns), got {arr.ndim}-D"]
            )
        if not (np.issubdtype(arr.dtype, np.integer) or arr.dtype == np.bool_):
            return self._result(
                [f"data type error: maze matrix must contain integer values (dtype {arr.dtype} is not supported)"]
            )
        out_of_range = ~np.isin(arr, (0, 1))
        if out_of_range.any():
            bad_values = np.unique(arr[out_of_range])[:5].tolist()
            return self._result([
                f"value range error: maze matrix contains "
                f"{int(np.count_nonzero(out_of_range))} value(s) outside the allowed range {{0, 1}}, "
                f"e.g. {bad_values}"
            ])

        maze = arr.astype(np.uint8)
        errors = []
        coords = {}
        for label, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = normalize_point(point, maze.shape, label)
            except (TypeError, ValueError) as exc:
                errors.append(f"coordinate error: {exc}")
                continue
            if maze[coord[0], coord[1]] != PATH:
                errors.append(f"coordinate error: {label} {coord} is a wall")
            else:
                coords[label] = coord

        if len(coords) == 2 and not errors:
            if not self._reachable(maze, coords["start_point"], coords["end_point"]):
                errors.append(
                    f"connectivity error: maze is disconnected, start_point "
                    f"{coords['start_point']} and end_point {coords['end_point']} are not connected"
                )
        return self._result(errors)

    @staticmethod
    def _reachable(maze, start, end):
        """Return True if end can be reached from start through open cells."""
        shape = maze.shape
        seen = {(start[0], start[1])}
        queue = deque([(start[0], start[1])])
        target = (end[0], end[1])
        while queue:
            cur = queue.popleft()
            if cur == target:
                return True
            for nb in neighbors4(cur, shape):
                if maze[nb[0], nb[1]] == PATH and nb not in seen:
                    seen.add(nb)
                    queue.append(nb)
        return False

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "is_valid": not errors,
            "errors": list(errors),
            "error_messages": list(errors),
        }
