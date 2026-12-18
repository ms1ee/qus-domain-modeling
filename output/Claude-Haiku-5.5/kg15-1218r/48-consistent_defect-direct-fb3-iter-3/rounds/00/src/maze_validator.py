"""Maze format and connectivity validation."""

import numpy as np

from algorithms.common import is_reachable, open_mask, point_to_list, to_point


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze matrix.

        Checks performed:
        * the input is a non-empty 2-D numpy.ndarray with an integer dtype;
        * every value is 0 (path) or 1 (wall);
        * optional start/end points are in bounds and on path cells;
        * when both points are given, the end is reachable from the start.

        Returns:
            dict with valid (bool), errors (list of str), error_message (str,
            semicolon-joined errors, empty when valid) and reachable (bool or
            None when not checked).
        """
        errors = []
        maze = None

        if maze_matrix is None:
            errors.append("Maze matrix is None; a numpy.ndarray is required")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"Maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        elif maze_matrix.size == 0:
            errors.append("Maze matrix is empty")
        else:
            if maze_matrix.ndim != 2:
                errors.append(
                    f"Maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s) "
                    f"with shape {maze_matrix.shape}"
                )
            if not np.issubdtype(maze_matrix.dtype, np.integer):
                errors.append(
                    f"Maze matrix must have an integer data type, got {maze_matrix.dtype}"
                )
            else:
                invalid = np.unique(maze_matrix[(maze_matrix != 0) & (maze_matrix != 1)])
                if invalid.size:
                    errors.append(
                        "Maze matrix contains values other than 0 and 1: "
                        f"{invalid[:10].tolist()}"
                    )
            if maze_matrix.ndim == 2 and not errors:
                maze = maze_matrix

        start = None
        end = None
        reachable = None
        if maze is not None:
            start = self._check_point(maze, start_point, "start_point", errors)
            end = self._check_point(maze, end_point, "end_point", errors)
            if start is not None and end is not None:
                reachable = is_reachable(open_mask(maze), start, end)
                if not reachable:
                    errors.append(
                        f"End point {point_to_list(end)} is not reachable from start point "
                        f"{point_to_list(start)}"
                    )

        return {
            "valid": not errors,
            "errors": errors,
            "error_message": "; ".join(errors),
            "reachable": reachable,
        }

    @staticmethod
    def _check_point(maze, value, label, errors):
        if value is None:
            return None
        try:
            point = to_point(value, label)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        rows, cols = maze.shape
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            errors.append(
                f"{label} {point_to_list(point)} is out of bounds for maze of shape {rows}x{cols}"
            )
            return None
        if maze[point] != 0:
            errors.append(
                f"{label} {point_to_list(point)} is a wall (value 1); it must be a path cell (value 0)"
            )
            return None
        return point
