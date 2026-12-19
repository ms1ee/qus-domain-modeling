"""Maze format and connectivity validation."""

import numpy as np

from config import PATH
from algorithms.common import normalize_point, count_components


class MazeValidator:
    """Validate maze matrices and optional start/end coordinates."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            - matrix is not None, not empty, 2-D and numeric;
            - all values are within {0, 1};
            - start/end (when given) are in bounds and open;
            - all open cells form a single connected region.

        Returns:
            dict with valid (bool), errors (list of str) and error_messages
            (same list as errors).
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
        if not np.any(maze == PATH):
            errors.append("maze contains no open (0) cells")
            return self._result(errors)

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

        components = count_components(maze)
        if components > 1:
            errors.append(
                f"maze is disconnected: open cells form {components} separate regions"
            )
        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "errors": list(errors),
            "error_messages": list(errors),
        }
