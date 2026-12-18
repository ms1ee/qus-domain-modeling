"""Maze structure, endpoint and connectivity validation."""

from __future__ import annotations

import numpy as np

from algorithms.grid_utils import (
    bfs_distances,
    check_matrix,
    check_point,
    count_open_regions,
)


class MazeValidator:
    """Validate maze matrices and optional endpoints.

    Attributes:
        strict_mode: when True the outer border must consist entirely of walls.
    """

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with:
                valid (bool), is_valid (bool, same value), errors (list[str]),
                error_messages (list[str], same content), is_connected (bool or None),
                rows (int or None), cols (int or None).
        """
        try:
            return self._validate(maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - validation must never crash
            return self._result([f"unexpected validation failure: {exc}"], None, None, None)

    def _validate(self, maze_matrix, start_point, end_point):
        errors = []

        if maze_matrix is not None and not isinstance(maze_matrix, (str, bytes, dict, set)):
            try:
                raw = np.asarray(maze_matrix)
            except (ValueError, TypeError):
                raw = None
            if raw is not None and raw.dtype.kind == "f":
                errors.append(
                    f"incorrect data type: maze matrix must use an integer dtype "
                    f"(0 path, 1 wall), got {raw.dtype}"
                )
                return self._result(errors, None, None, None)

        arr, matrix_errors = check_matrix(maze_matrix)
        errors.extend(matrix_errors)
        if arr is None:
            return self._result(errors, None, None, None)

        rows, cols = arr.shape
        if self.strict_mode:
            border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]])
            if not (border == 1).all():
                errors.append("strict mode: outer border must consist of walls only")

        start = None
        end = None
        if start_point is not None:
            start, point_errors = check_point(start_point, arr.shape, "start_point")
            errors.extend(point_errors)
            if start is not None and arr[start] == 1:
                errors.append(f"start_point {list(start)} is a wall cell")
        if end_point is not None:
            end, point_errors = check_point(end_point, arr.shape, "end_point")
            errors.extend(point_errors)
            if end is not None and arr[end] == 1:
                errors.append(f"end_point {list(end)} is a wall cell")

        connected = None
        if not np.any(arr == 0):
            errors.append("maze has no open (path) cells")
        else:
            regions = count_open_regions(arr)
            connected = regions == 1
            if regions > 1:
                errors.append(f"maze is disconnected: found {regions} separate open regions")

        if (start is not None and end is not None
                and arr[start] == 0 and arr[end] == 0):
            if end not in bfs_distances(arr, start):
                errors.append(
                    f"no path exists between start_point {list(start)} and end_point {list(end)}"
                )

        return self._result(errors, connected, rows, cols)

    @staticmethod
    def _result(errors, connected, rows, cols):
        valid = len(errors) == 0
        return {
            "valid": valid,
            "is_valid": valid,
            "errors": list(errors),
            "error_messages": list(errors),
            "is_connected": connected,
            "rows": rows,
            "cols": cols,
        }
