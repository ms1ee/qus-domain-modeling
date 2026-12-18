"""Maze format and reachability validation."""

import numpy as np

from algorithms.bfs_solver import reachable_cells


def normalize_point(point, name="point"):
    """Convert a [row, col] sequence into a tuple of Python ints.

    Raises:
        ValueError: If the point is not a length-2 sequence of integers.
    """
    if point is None or isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, col] sequence, got {point!r}")
    try:
        values = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, col] sequence, got {point!r}") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must have exactly 2 coordinates, got {len(values)}")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        result.append(int(value))
    return (result[0], result[1])


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def check_format(self, maze_matrix):
        """Check the matrix type, dtype, shape and value range.

        Returns:
            list[str]: Error descriptions; empty when the format is valid.
        """
        if maze_matrix is None:
            return ["maze matrix is None"]
        if not isinstance(maze_matrix, np.ndarray):
            return [f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
        if maze_matrix.size == 0:
            return ["maze matrix is empty"]
        if maze_matrix.ndim != 2:
            return [
                f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions "
                f"(shape {maze_matrix.shape})"
            ]
        if maze_matrix.dtype.kind not in "biu":
            return [
                f"unsupported maze data type {maze_matrix.dtype}; "
                "expected integer or boolean values"
            ]
        errors = []
        invalid = ~np.isin(maze_matrix, [0, 1])
        if invalid.any():
            samples = maze_matrix[invalid][:3].tolist()
            errors.append(
                f"maze matrix contains {int(invalid.sum())} value(s) other than 0 and 1 "
                f"(examples: {samples})"
            )
        return errors

    def check_point(self, maze_matrix, point, name="point"):
        """Check that a point is a valid open cell inside the maze.

        Returns:
            list[str]: Error descriptions; empty when the point is valid.
        """
        try:
            row, col = normalize_point(point, name)
        except ValueError as exc:
            return [str(exc)]
        rows, cols = maze_matrix.shape
        if not (0 <= row < rows and 0 <= col < cols):
            return [f"{name} {[row, col]} is out of bounds for maze shape {(rows, cols)}"]
        if maze_matrix[row, col] != 0:
            return [f"{name} {[row, col]} is a wall (value 1), not a path cell"]
        return []

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix and optionally its start and end points.

        Returns:
            dict: ``valid`` (bool), ``errors`` (list[str]), ``message`` (str),
            ``reachable`` (bool or None when not checked).
        """
        errors = self.check_format(maze_matrix)
        reachable = None
        if not errors:
            if start_point is not None:
                errors += self.check_point(maze_matrix, start_point, "start_point")
            if end_point is not None:
                errors += self.check_point(maze_matrix, end_point, "end_point")
            if not errors and start_point is not None and end_point is not None:
                start = normalize_point(start_point, "start_point")
                end = normalize_point(end_point, "end_point")
                reachable = end in reachable_cells(maze_matrix, start)
                if not reachable:
                    errors.append(
                        f"end point {list(end)} is not reachable from start point "
                        f"{list(start)} (maze is disconnected)"
                    )
        valid = not errors
        return {
            "valid": valid,
            "errors": errors,
            "message": "maze is valid" if valid else "; ".join(errors),
            "reachable": reachable,
        }
