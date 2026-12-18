"""Maze format validation: values, dtype, shape, endpoints and reachability."""

import numpy as np

from algorithms.common import bfs_distances, coerce_point
from config import PATH_VALUE


class MazeValidator:
    """Validates maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns:
            dict with valid (bool), errors (list[str]), message (str),
            start_point and end_point (validated [row, col] or None).
        """
        errors = []
        points = {}

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"Data type error: maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
        elif maze_matrix.size == 0:
            errors.append("Empty maze: maze_matrix contains no elements")
        else:
            if maze_matrix.ndim != 2:
                errors.append(f"Shape error: maze_matrix must be 2-D, got shape {maze_matrix.shape}")
            dtype_ok = np.issubdtype(maze_matrix.dtype, np.integer) or maze_matrix.dtype == np.bool_
            if not dtype_ok:
                errors.append(
                    f"Data type error: maze_matrix dtype is {maze_matrix.dtype}; an integer dtype is required"
                )
            elif np.any((maze_matrix != 0) & (maze_matrix != 1)):
                invalid = int(np.count_nonzero((maze_matrix != 0) & (maze_matrix != 1)))
                errors.append(
                    f"Value error: {invalid} element(s) are neither 0 (path) nor 1 (wall)"
                )

        if not errors:
            maze = maze_matrix
            for name, point in (("start_point", start_point), ("end_point", end_point)):
                if point is None:
                    continue
                try:
                    row, col = coerce_point(point, name)
                except (TypeError, ValueError) as exc:
                    errors.append(f"Coordinate error: {exc}")
                    continue
                rows, cols = maze.shape
                if not (0 <= row < rows and 0 <= col < cols):
                    errors.append(
                        f"Coordinate error: {name} {[row, col]} is out of bounds for shape {rows}x{cols}"
                    )
                elif int(maze[row, col]) != PATH_VALUE:
                    errors.append(f"Wall error: {name} {[row, col]} is a wall")
                else:
                    points[name] = (row, col)

            if "start_point" in points and "end_point" in points:
                distances = bfs_distances(maze, points["start_point"])
                if points["end_point"] not in distances:
                    errors.append(
                        f"Reachability error: end_point {list(points['end_point'])} cannot be "
                        f"reached from start_point {list(points['start_point'])}"
                    )

        valid = not errors
        message = "Maze is valid." if valid else "Maze is invalid: " + "; ".join(errors)
        return {
            "valid": valid,
            "errors": errors,
            "message": message,
            "start_point": list(points["start_point"]) if "start_point" in points else None,
            "end_point": list(points["end_point"]) if "end_point" in points else None,
        }
