"""Maze matrix and start/end point validation."""

import numpy as np

from algorithms.grid_utils import (
    check_in_bounds,
    count_open_components,
    normalize_point,
    reachable_cells,
)


class MazeValidator:
    """Validates maze matrices and optional start/end points.

    Attributes:
        min_value: smallest allowed cell value (open cell).
        max_value: largest allowed cell value (wall).
    """

    def __init__(self, min_value=0, max_value=1):
        self.min_value = min_value
        self.max_value = max_value

    def validate_matrix(self, maze_matrix):
        """Check type, shape, dtype and value range of a maze matrix.

        Returns:
            list of error message strings (empty when valid).
        """
        if not isinstance(maze_matrix, np.ndarray):
            return [
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            ]
        if maze_matrix.size == 0:
            return ["maze_matrix is empty"]
        if maze_matrix.ndim != 2:
            return [
                f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
            ]
        if maze_matrix.dtype.kind not in "iuf":
            return [f"maze_matrix must contain numeric values, got dtype {maze_matrix.dtype}"]

        errors = []
        if maze_matrix.dtype.kind == "f" and not np.all(np.isfinite(maze_matrix)):
            errors.append("maze_matrix contains NaN or infinite values")

        valid_mask = (maze_matrix == self.min_value) | (maze_matrix == self.max_value)
        invalid_count = int(np.count_nonzero(~valid_mask))
        if invalid_count:
            example = maze_matrix[~valid_mask].ravel()[0]
            errors.append(
                f"maze_matrix values must be {self.min_value} (open) or "
                f"{self.max_value} (wall); found {invalid_count} invalid value(s), "
                f"e.g. {example}"
            )
        return errors

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optional start/end points.

        Checks format, that start/end are in bounds and open, that open cells
        form one connected region, and that end is reachable from start.

        Returns:
            dict with keys:
                valid (bool): True when no errors were found.
                errors (list[str]): descriptive error messages.
        """
        errors = self.validate_matrix(maze_matrix)
        if errors:
            return self._result(errors)

        maze = maze_matrix
        start = end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, "start_point")
                check_in_bounds(start, maze.shape, "start_point")
                if maze[start] != 0:
                    errors.append("start_point must be an open cell (value 0)")
                    start = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                start = None
        if end_point is not None:
            try:
                end = normalize_point(end_point, "end_point")
                check_in_bounds(end, maze.shape, "end_point")
                if maze[end] != 0:
                    errors.append("end_point must be an open cell (value 0)")
                    end = None
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                end = None

        if not np.any(maze == 0):
            errors.append("maze contains no open cells (value 0)")
        else:
            regions = count_open_components(maze)
            if regions > 1:
                errors.append(
                    f"maze is disconnected: open cells form {regions} separate regions"
                )
            if start is not None and end is not None:
                if not reachable_cells(maze, start)[end]:
                    errors.append("end_point is unreachable from start_point")

        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {"valid": not errors, "errors": list(errors)}
