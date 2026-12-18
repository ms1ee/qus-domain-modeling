"""Maze format, endpoint and connectivity validation."""

import numpy as np

from algorithms._common import passable_coords, reachable_cells, to_coord


class MazeValidator:
    """Validates maze matrices and optional start/end points.

    Returns dicts with keys: valid (bool) and error_messages (list[str]).
    """

    def __init__(self, strict_mode=False):
        self.strict_mode = strict_mode

    def validate(self, maze_matrix, start_point=None, end_point=None):
        errors = []

        if not isinstance(maze_matrix, np.ndarray):
            return self._result([
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            ])
        if maze_matrix.size == 0:
            return self._result(["maze_matrix is empty"])
        if maze_matrix.ndim != 2:
            return self._result([
                f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
            ])

        h, w = maze_matrix.shape
        if not (np.issubdtype(maze_matrix.dtype, np.integer) or maze_matrix.dtype == np.bool_):
            return self._result([
                f"maze_matrix has incorrect data type {maze_matrix.dtype}; integer dtype (uint8) required"
            ])
        if self.strict_mode and maze_matrix.dtype != np.uint8:
            errors.append(f"strict mode: maze_matrix dtype must be uint8, got {maze_matrix.dtype}")

        invalid_values = sorted({int(v) for v in np.unique(maze_matrix) if int(v) not in (0, 1)})
        if invalid_values:
            return self._result([
                f"maze_matrix contains values other than 0 and 1: {invalid_values[:10]}"
            ])

        if self.strict_mode:
            if h % 2 == 0 or w % 2 == 0:
                errors.append(
                    f"strict mode: maze shape must have odd dimensions (2*cells+1), got {(h, w)}"
                )
            if (
                np.any(maze_matrix[0, :] == 0) or np.any(maze_matrix[-1, :] == 0)
                or np.any(maze_matrix[:, 0] == 0) or np.any(maze_matrix[:, -1] == 0)
            ):
                errors.append("strict mode: maze border must consist of walls (1)")

        passable_total = int(np.count_nonzero(maze_matrix == 0))
        if passable_total == 0:
            errors.append("maze has no passable cells (all walls)")
            return self._result(errors)

        start = self._check_point(maze_matrix, start_point, "start_point", errors)
        end = self._check_point(maze_matrix, end_point, "end_point", errors)

        base = start if start is not None else passable_coords(maze_matrix)[0]
        reached = reachable_cells(maze_matrix, base)

        if end is not None and end not in reached:
            errors.append(
                f"end_point {list(end)} is not reachable from start_point {list(base)}"
            )

        unreachable = passable_total - len(reached)
        if unreachable > 0:
            errors.append(
                f"maze is disconnected: {unreachable} passable cell(s) cannot be reached "
                f"from {list(base)}"
            )

        return self._result(errors)

    @staticmethod
    def _check_point(maze, point, name, errors):
        if point is None:
            return None
        try:
            coord = to_coord(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        r, c = coord
        h, w = maze.shape
        if not (0 <= r < h and 0 <= c < w):
            errors.append(f"{name} {list(coord)} is out of bounds for maze shape {(h, w)}")
            return None
        if maze[r, c] != 0:
            errors.append(f"{name} {list(coord)} lies on a wall")
            return None
        return coord

    @staticmethod
    def _result(errors):
        return {
            "valid": len(errors) == 0,
            "error_messages": list(errors),
        }
