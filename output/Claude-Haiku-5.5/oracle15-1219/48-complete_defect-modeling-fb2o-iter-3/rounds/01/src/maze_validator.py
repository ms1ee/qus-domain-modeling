"""Maze format and connectivity validation.

Format checks (emptiness, dimensionality, numeric dtype, value range 0/1,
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

        Checks performed:
            - matrix is not None, not empty, 2-D and numeric;
            - all values are within {0, 1};
            - start/end (when given) are in bounds and open;
            - when both start and end are given, they are connected.

        Returns:
            dict with valid (bool), is_valid (bool, same value), errors
            (list of str) and error_messages (same list as errors).
        """
        errors = []
        if maze_matrix is None:
            return self._result(["maze matrix is None"])
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            return self._result([f"maze matrix cannot be converted to an array: {exc}"])
        if arr.size == 0:
            return self._result(["maze matrix is empty"])
        if arr.ndim != 2:
            return self._result([f"maze matrix must be 2-D, got {arr.ndim}-D"])
        if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
            return self._result(
                [f"maze matrix contains non-numeric values (dtype {arr.dtype})"]
            )
        invalid = ~np.isin(arr, (0, 1))
        if invalid.any():
            bad_values = np.unique(arr[invalid])[:5].tolist()
            errors.append(
                f"maze matrix contains {int(np.count_nonzero(invalid))} value(s) outside "
                f"{{0, 1}}, e.g. {bad_values}"
            )
            return self._result(errors)

        maze = arr.astype(np.uint8)
        coords = {}
        for label, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            try:
                coord = normalize_point(point, maze.shape, label)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            if maze[coord[0], coord[1]] != PATH:
                errors.append(f"{label} {coord} is a wall")
            else:
                coords[label] = coord

        if (len(coords) == 2 and not errors):
            if not self._reachable(maze, coords["start_point"], coords["end_point"]):
                errors.append(
                    f"maze is disconnected: start_point {coords['start_point']} and "
                    f"end_point {coords['end_point']} are not connected"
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
