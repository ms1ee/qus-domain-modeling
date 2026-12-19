"""Maze format and solvability validation."""

import numpy as np

from maze_common import PATH_VALUE, is_reachable, normalize_coordinate


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks: integer dtype, 2-D non-empty shape, values only 0/1, and when
        start/end are given: in-bounds, on a path cell (1) and reachable.

        Returns a dict with valid (bool), is_valid (alias), error_messages (list[str]).
        """
        errors = []
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return self._result(errors)
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return self._result(errors)

        if arr.dtype.kind not in ("i", "u"):
            errors.append(
                f"incorrect data type {arr.dtype}: maze matrix must have an integer dtype"
            )
        if arr.size == 0:
            errors.append("maze matrix is empty")
        elif arr.ndim != 2:
            errors.append(
                f"incorrect shape {arr.shape}: maze matrix must be 2-dimensional"
            )
        values_ok = True
        if arr.size > 0 and arr.dtype.kind in ("b", "i", "u", "f"):
            invalid = ~np.isin(arr, (0, 1))
            if invalid.any():
                values_ok = False
                bad = sorted(set(arr[invalid].tolist()))[:5]
                errors.append(f"matrix contains values other than 0 and 1: {bad}")

        start = end = None
        points_ok = True
        if start_point is not None:
            try:
                start = normalize_coordinate(start_point, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                points_ok = False
        if end_point is not None:
            try:
                end = normalize_coordinate(end_point, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                points_ok = False

        grid_ok = arr.ndim == 2 and arr.size > 0 and values_ok
        if grid_ok:
            height, width = arr.shape
            for name, point in (("start_point", start), ("end_point", end)):
                if point is None:
                    continue
                if not (0 <= point[0] < height and 0 <= point[1] < width):
                    errors.append(f"{name} {point} is out of bounds for shape {arr.shape}")
                    points_ok = False
                elif arr[point[0], point[1]] != PATH_VALUE:
                    errors.append(f"{name} {point} is a wall")
                    points_ok = False

            if start is not None and end is not None and points_ok:
                grid = arr.tolist()
                if not is_reachable(grid, start, end):
                    errors.append(f"end point {end} is not reachable from start point {start}")

        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {
            "valid": not errors,
            "is_valid": not errors,
            "error_messages": list(errors),
        }
