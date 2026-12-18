"""Maze format, value, shape, and connectivity validation."""

import numpy as np

from common import count_open_components, is_numeric_dtype, normalize_point, reachable_cells


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def __init__(self, strict_mode=True):
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict with keys: valid (bool), is_valid (bool), error_messages (list[str]).
        """
        errors = []
        if maze_matrix is None:
            errors.append("maze matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
        elif maze_matrix.size == 0:
            errors.append("maze matrix is empty")
        elif maze_matrix.ndim != 2:
            errors.append(f"maze matrix must be 2-dimensional, got shape {maze_matrix.shape}")
        elif not is_numeric_dtype(maze_matrix.dtype):
            errors.append(f"maze matrix must contain numeric values, got dtype {maze_matrix.dtype}")
        else:
            if self.strict_mode and maze_matrix.dtype != np.uint8:
                errors.append(f"incorrect data type {maze_matrix.dtype}: maze matrices must be uint8")
            invalid = np.unique(maze_matrix[(maze_matrix != 0) & (maze_matrix != 1)])
            if invalid.size:
                errors.append(f"maze contains values other than 0 and 1: {invalid[:5].tolist()}")
            else:
                errors.extend(self._check_structure(maze_matrix, start_point, end_point))
        return {
            "valid": not errors,
            "is_valid": not errors,
            "error_messages": errors,
        }

    @staticmethod
    def _check_structure(maze, start_point, end_point):
        errors = []
        if not (maze == 0).any():
            errors.append("maze has no open paths (all cells are walls)")
            return errors

        components = count_open_components(maze)
        if components > 1:
            errors.append(f"maze is disconnected: found {components} separate open regions")

        start = end = None
        if start_point is not None:
            try:
                start = normalize_point(start_point, "start_point")
                errors.extend(_point_errors(maze, start, "start_point"))
            except (TypeError, ValueError) as exc:
                errors.append(f"invalid start_point: {exc}")
                start = None
        if end_point is not None:
            try:
                end = normalize_point(end_point, "end_point")
                errors.extend(_point_errors(maze, end, "end_point"))
            except (TypeError, ValueError) as exc:
                errors.append(f"invalid end_point: {exc}")
                end = None

        if start is not None and end is not None and not _point_errors(maze, start, "start_point") \
                and not _point_errors(maze, end, "end_point"):
            if tuple(end) not in reachable_cells(maze, start):
                errors.append(f"end point {end} is not reachable from start point {start}")
        return errors


def _point_errors(maze, point, name):
    row, col = point
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        return [f"{name} {point} is out of bounds for maze shape {maze.shape}"]
    if maze[row, col] != 0:
        return [f"{name} {point} is a wall"]
    return []
