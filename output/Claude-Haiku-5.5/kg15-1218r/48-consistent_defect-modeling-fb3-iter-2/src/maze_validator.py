"""Maze format and reachability validation."""

import numpy as np

from algorithms.grid_utils import distances_from, parse_point


class MazeValidator:
    """Validate maze matrices and optional start/end points.

    Checks performed:
        * matrix is not None, not empty, convertible to an array
        * matrix is numeric (no strings or objects)
        * matrix has an integer or boolean dtype
        * matrix is 2-dimensional
        * matrix values are only 0 (path) or 1 (wall)
        * start/end points (if given) are in bounds and are path cells
        * end is reachable from start (if both are given)

    Attributes:
        allowed_values (list[int]): permitted cell values.
    """

    allowed_values = [0, 1]

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with 'valid' (bool), 'is_valid' (bool alias) and
            'error_messages' (list of str; empty when valid).
        """
        errors = []
        maze = self._check_matrix(maze_matrix, errors)
        if maze is None:
            return self._result(errors)

        start = self._check_point(start_point, "start_point", maze, errors)
        end = self._check_point(end_point, "end_point", maze, errors)

        if (
            start is not None
            and end is not None
            and start_point is not None
            and end_point is not None
        ):
            dist = distances_from(maze, start)
            if dist[end] < 0:
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)} (maze is disconnected)"
                )
        return self._result(errors)

    @staticmethod
    def _result(errors):
        return {
            "valid": len(errors) == 0,
            "is_valid": len(errors) == 0,
            "error_messages": errors,
        }

    @staticmethod
    def _check_matrix(maze_matrix, errors):
        if maze_matrix is None:
            errors.append("maze matrix is None")
            return None
        if isinstance(maze_matrix, np.ndarray):
            array = maze_matrix
        else:
            try:
                array = np.asarray(maze_matrix)
            except Exception:  # noqa: BLE001
                errors.append("maze matrix cannot be converted to an array")
                return None
        if array.dtype.kind in ("U", "S", "O"):
            errors.append(f"maze matrix contains non-numeric values (dtype {array.dtype})")
            return None
        if array.size == 0:
            errors.append("maze matrix is empty")
            return None
        if array.ndim != 2:
            errors.append(f"incorrect maze matrix shape {array.shape}: must be 2-dimensional")
            return None
        if array.dtype.kind not in ("b", "i", "u"):
            errors.append(
                f"incorrect data type {array.dtype}: maze matrix must use an integer or boolean dtype"
            )
            return None
        invalid = np.unique(array[(array != 0) & (array != 1)])
        if invalid.size:
            errors.append(
                f"maze matrix contains values other than 0 and 1: {invalid.tolist()[:10]}"
            )
            return None
        return array

    @staticmethod
    def _check_point(point, name, maze, errors):
        if point is None:
            return None
        try:
            parsed = parse_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        row, col = parsed
        if not (0 <= row < maze.shape[0] and 0 <= col < maze.shape[1]):
            errors.append(
                f"{name} {[row, col]} is out of bounds for maze shape {maze.shape}"
            )
            return None
        if maze[row, col] != 0:
            errors.append(f"{name} {[row, col]} is a wall (value 1), not a path cell")
            return None
        return parsed
