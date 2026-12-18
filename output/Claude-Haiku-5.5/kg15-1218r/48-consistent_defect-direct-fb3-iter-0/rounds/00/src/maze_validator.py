"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import bfs_distances, parse_point
from config import MIN_MAZE_SIZE  # noqa: F401  (kept for documentation parity)


class MazeValidator:
    """Checks maze matrices for format errors and start/end reachability."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix and optional endpoints.

        Checks performed:
            * matrix is present, non-empty and 2-dimensional (shape)
            * integer dtype (data type)
            * values are only 0 (path) or 1 (wall) (value range)
            * start/end, when given, are in bounds and on path cells
            * end is reachable from start (connectivity)

        Returns:
            dict with valid (bool), errors (list of str) and message (str).
        """
        errors = []
        arr = self._to_array(maze_matrix, errors)
        matrix_ok = arr is not None and self._check_matrix(arr, errors)

        shape = arr.shape if (arr is not None and arr.ndim == 2) else None
        start = self._check_point(start_point, "start_point", shape,
                                  arr if matrix_ok else None, errors)
        end = self._check_point(end_point, "end_point", shape,
                                arr if matrix_ok else None, errors)

        if matrix_ok and start is not None and end is not None:
            reachable = bfs_distances(arr, start)
            if end not in reachable:
                errors.append(
                    f"end point {list(end)} is not reachable from start point "
                    f"{list(start)} (maze is disconnected)"
                )

        valid = not errors
        message = "Maze is valid." if valid else "; ".join(errors)
        return {"valid": valid, "errors": errors, "message": message}

    @staticmethod
    def _to_array(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            return maze_matrix
        if isinstance(maze_matrix, (list, tuple)):
            try:
                return np.array(maze_matrix)
            except (ValueError, TypeError):
                errors.append("maze matrix is ragged and has an incorrect shape")
                return None
        errors.append(
            "incorrect data type: expected numpy.ndarray or list of lists, "
            f"got {type(maze_matrix).__name__}"
        )
        return None

    @staticmethod
    def _check_matrix(arr, errors):
        if arr.size == 0:
            errors.append("maze matrix is empty")
            return False
        if arr.ndim != 2:
            errors.append(
                f"incorrect shape {tuple(arr.shape)}: maze matrix must be 2-dimensional"
            )
            return False
        if arr.dtype.kind not in "iu":
            if arr.dtype.kind in "bf":
                errors.append(
                    f"incorrect data type {arr.dtype}: maze matrix must use an integer dtype"
                )
            else:
                errors.append(
                    f"maze matrix contains non-numeric values (dtype {arr.dtype})"
                )
            return False
        invalid = ~np.isin(arr, (0, 1))
        if invalid.any():
            count = int(np.count_nonzero(invalid))
            sample = arr[invalid].flat[0]
            errors.append(
                f"maze matrix contains {count} value(s) other than 0 and 1 "
                f"(e.g. {int(sample)})"
            )
            return False
        return True

    @staticmethod
    def _check_point(point, name, shape, matrix, errors):
        if point is None:
            return None
        try:
            row, col = parse_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if shape is not None:
            if not (0 <= row < shape[0] and 0 <= col < shape[1]):
                errors.append(
                    f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}"
                )
                return None
        if matrix is not None and matrix[row, col] != 0:
            errors.append(f"{name} {[row, col]} is a wall (value 1), not a path cell")
            return None
        return row, col
