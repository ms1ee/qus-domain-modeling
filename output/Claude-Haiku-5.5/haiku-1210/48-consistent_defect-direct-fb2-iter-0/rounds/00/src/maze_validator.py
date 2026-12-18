"""Maze matrix and start/end validation."""

import numpy as np

from config import PATH_VALUE
from utils.grid import in_bounds, is_reachable, normalize_point


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def check_structure(self, maze_matrix):
        """Return a list of error strings for the matrix (empty list if structurally valid)."""
        if not isinstance(maze_matrix, np.ndarray):
            return [f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
        if not np.issubdtype(maze_matrix.dtype, np.integer):
            return [
                f"maze_matrix has incorrect data type {maze_matrix.dtype}; "
                "expected an integer dtype such as uint8 or int32"
            ]
        if maze_matrix.ndim != 2:
            return [
                f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s) "
                f"with shape {maze_matrix.shape}"
            ]
        if maze_matrix.size == 0:
            return ["maze_matrix is empty"]
        invalid = ~np.isin(maze_matrix, [0, 1])
        if invalid.any():
            values = np.unique(maze_matrix[invalid])[:5].tolist()
            return [f"maze_matrix contains values other than 0 and 1 (examples: {values})"]
        return []

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze and optionally its start/end points and reachability.

        Returns a dict: valid (bool), errors (list[str]), error_message (str), message (str).
        """
        errors = self.check_structure(maze_matrix)
        if not errors:
            start = self._check_point(maze_matrix, start_point, "start_point", errors)
            end = self._check_point(maze_matrix, end_point, "end_point", errors)
            if start is not None and end is not None and not errors:
                if not is_reachable(maze_matrix, start, end):
                    errors.append(f"end point {list(end)} is not reachable from start point {list(start)}")
        return self._build_result(errors)

    @staticmethod
    def _check_point(maze, point, label, errors):
        if point is None:
            return None
        try:
            coord = normalize_point(point, label)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if not in_bounds(maze.shape, coord):
            errors.append(f"{label} {list(coord)} is out of bounds for maze shape {maze.shape}")
            return None
        if maze[coord] != PATH_VALUE:
            errors.append(f"{label} {list(coord)} lies on a wall cell")
            return None
        return coord

    @staticmethod
    def _build_result(errors):
        valid = not errors
        return {
            "valid": valid,
            "errors": list(errors),
            "error_message": "; ".join(errors),
            "message": "Maze is valid" if valid else "Maze validation failed",
        }
