"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import bfs_distances, normalize_point
from config import PATH_VALUE


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Checks performed:
            - matrix exists, is convertible to an array and is non-empty
            - integer (or bool) data type
            - two-dimensional shape
            - values only 0 (path) and 1 (wall)
            - start/end points (if given) are in bounds and open
            - end is reachable from start (if both are given)

        Returns:
            dict with keys: valid (bool), errors (list[str]), message (str).
        """
        errors = []
        matrix = self._coerce(maze_matrix, errors)
        if matrix is not None and self._check_format(matrix, errors):
            start = self._check_point(matrix, start_point, "start_point", errors)
            end = self._check_point(matrix, end_point, "end_point", errors)
            if start is not None and end is not None:
                dist, _ = bfs_distances(matrix, start)
                if dist[end] < 0:
                    errors.append(
                        f"end_point {list(end)} is not reachable from start_point "
                        f"{list(start)}: the maze is disconnected"
                    )
        valid = not errors
        message = "Maze is valid" if valid else "; ".join(errors)
        return {"valid": valid, "errors": errors, "message": message}

    @staticmethod
    def _coerce(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix
        try:
            return np.array(maze_matrix)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"maze matrix cannot be converted to an array: {exc}")
            return None

    @staticmethod
    def _check_format(matrix, errors):
        ok = True
        if matrix.size == 0:
            errors.append("empty maze matrix: no elements present")
            return False
        if matrix.dtype.kind not in "biu":
            errors.append(
                f"incorrect data type {matrix.dtype}: maze matrix must contain integers (0 and 1)"
            )
            return False
        if matrix.ndim != 2:
            errors.append(f"incorrect shape {matrix.shape}: maze matrix must be 2-dimensional")
            return False
        invalid = (matrix != 0) & (matrix != 1)
        if np.any(invalid):
            bad_count = int(np.count_nonzero(invalid))
            example = matrix[invalid].flat[0]
            errors.append(
                f"maze matrix contains {bad_count} value(s) other than 0 and 1 (e.g. {example})"
            )
            ok = False
        return ok

    @staticmethod
    def _check_point(matrix, point, name, errors):
        if point is None:
            return None
        try:
            row, col = normalize_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(f"{name} is invalid: {exc}")
            return None
        rows, cols = matrix.shape
        if not (0 <= row < rows and 0 <= col < cols):
            errors.append(f"{name} {[row, col]} is out of bounds for maze shape {matrix.shape}")
            return None
        if matrix[row, col] != PATH_VALUE:
            errors.append(f"{name} {[row, col]} is a wall")
            return None
        return row, col
