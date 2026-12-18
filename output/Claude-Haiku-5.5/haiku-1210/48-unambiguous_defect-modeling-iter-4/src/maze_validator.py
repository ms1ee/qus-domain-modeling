"""Maze validation: format, values, endpoints and connectivity checks."""

import numpy as np

from config import OPEN
from grid_utils import count_components, parse_point


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def __init__(self, strict_mode=False):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Returns:
            dict with keys: valid (bool), errors (list[str]),
            error_messages (list[str], same content), message (str).
        """
        matrix, errors = self._coerce(maze_matrix)
        if matrix is not None:
            errors.extend(self._check(matrix, start_point, end_point))
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "error_messages": list(errors),
            "message": "Maze is valid." if not errors else "; ".join(errors),
        }

    @staticmethod
    def _coerce(maze_matrix):
        if maze_matrix is None:
            return None, ["maze_matrix must not be None"]
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix, []
        if isinstance(maze_matrix, (list, tuple)):
            try:
                arr = np.array(maze_matrix)
            except (ValueError, TypeError) as exc:
                return None, [f"maze_matrix is not a rectangular array: {exc}"]
            if arr.dtype == object:
                return None, ["maze_matrix contains non-numeric or ragged entries"]
            return arr, []
        return None, [
            f"maze_matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
        ]

    def _check(self, matrix, start_point, end_point):
        errors = []
        if matrix.size == 0:
            return ["maze_matrix is empty"]
        if matrix.ndim != 2:
            return [f"maze_matrix must be 2-dimensional, got {matrix.ndim} dimension(s)"]
        dtype = matrix.dtype
        if dtype != np.bool_ and not np.issubdtype(dtype, np.number):
            return [f"maze_matrix contains non-numeric values (dtype {dtype})"]

        invalid = [v for v in np.unique(matrix).tolist() if v not in (0, 1)]
        if invalid:
            errors.append(
                f"invalid cell values {invalid[:5]}: only 0 (open path) and 1 (wall) are allowed"
            )

        if self.strict_mode:
            if matrix.shape[0] != matrix.shape[1]:
                errors.append("strict mode requires a square maze")
            if not (np.issubdtype(dtype, np.integer) or dtype == np.bool_):
                errors.append("strict mode requires an integer or boolean dtype")

        if not np.any(matrix == OPEN):
            errors.append("maze has no open cells")

        for name, point in (("start_point", start_point), ("end_point", end_point)):
            if point is None:
                continue
            parsed, err = parse_point(point, matrix.shape, name)
            if err is not None:
                errors.append(err)
                continue
            if matrix[parsed] != OPEN:
                errors.append(f"{name} {list(parsed)} is a wall")

        if np.any(matrix == OPEN):
            components = count_components(matrix)
            if components > 1:
                errors.append(
                    f"maze is disconnected: found {components} separate open regions"
                )
        return errors
