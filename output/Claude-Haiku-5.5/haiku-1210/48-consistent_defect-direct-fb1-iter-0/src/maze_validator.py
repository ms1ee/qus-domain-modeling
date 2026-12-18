"""Maze format and solvability validation."""

import numpy as np

from algorithms._common import bfs_distances, parse_point, check_bounds
from config import PATH_VALUE


class MazeValidator:
    """Validate maze matrices and optional start/end points.

    Detected problems include: non-numeric or non-integer dtypes, wrong
    dimensionality, empty matrices, values other than 0/1, invalid or wall
    start/end points, and end points unreachable from the start point.
    """

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with keys:
              valid (bool), errors (list[str]), message (str).
        """
        errors = []
        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                "incorrect data type: maze matrix must be a numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            )
            return self._result(errors)

        if maze_matrix.dtype.kind not in ("i", "u"):
            errors.append(
                "incorrect data type: expected an integer dtype (e.g. uint8 or int32), "
                f"got {maze_matrix.dtype}"
            )

        if maze_matrix.size == 0:
            errors.append("empty maze matrix: no elements")
            return self._result(errors)

        if maze_matrix.ndim != 2:
            errors.append(
                f"incorrect shape: expected a 2-D matrix, got {maze_matrix.ndim}-D "
                f"shape {maze_matrix.shape}"
            )
            return self._result(errors)

        invalid_mask = ~np.isin(maze_matrix, [0, 1])
        if invalid_mask.any():
            bad_values = np.unique(maze_matrix[invalid_mask])[:5].tolist()
            errors.append(
                f"invalid values: {int(invalid_mask.sum())} element(s) are not 0 or 1 "
                f"(examples: {bad_values})"
            )

        if errors:
            return self._result(errors)

        start = None
        end = None
        if start_point is not None:
            start = self._check_point(maze_matrix, start_point, "start_point", errors)
        if end_point is not None:
            end = self._check_point(maze_matrix, end_point, "end_point", errors)

        if start is not None and end is not None and not errors:
            reachable = bfs_distances(maze_matrix, start)
            if end not in reachable:
                errors.append(
                    f"unreachable: end point {list(end)} cannot be reached from start point "
                    f"{list(start)} (maze is disconnected)"
                )

        return self._result(errors)

    @staticmethod
    def _check_point(matrix, point, name, errors):
        try:
            coords = parse_point(point, name)
            check_bounds(coords, matrix.shape, name)
        except ValueError as exc:
            errors.append(f"invalid {name}: {exc}")
            return None
        node = (coords[0], coords[1])
        if matrix[node] != PATH_VALUE:
            errors.append(f"invalid {name}: {coords} is a wall cell")
            return None
        return node

    @staticmethod
    def _result(errors):
        valid = len(errors) == 0
        return {
            "valid": valid,
            "errors": list(errors),
            "message": "Maze is valid" if valid else "; ".join(errors),
        }
