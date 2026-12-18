"""Maze format and reachability validation."""

import numpy as np

from config import PATH
from utils.grid_utils import bfs_distances, in_bounds, parse_coordinate


class MazeValidator:
    """Validate maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None):
        """Validate a maze.

        Returns a dict:
            valid: bool
            errors: list of error descriptions
            message: human-readable summary
        """
        errors = []

        if maze_matrix is None:
            errors.append("maze matrix is None")
        elif not isinstance(maze_matrix, np.ndarray):
            errors.append(
                "incorrect data type: maze matrix must be numpy.ndarray, "
                f"got {type(maze_matrix).__name__}"
            )
        elif self._check_matrix(maze_matrix, errors):
            maze = maze_matrix
            start = self._check_point(maze, start_point, "start point", errors) if start_point is not None else None
            end = self._check_point(maze, end_point, "end point", errors) if end_point is not None else None
            if start is not None and end is not None:
                if end not in bfs_distances(maze, start):
                    errors.append(
                        f"end point {list(end)} is not reachable from start point {list(start)}"
                    )

        valid = not errors
        message = "Maze is valid." if valid else "; ".join(errors)
        return {"valid": valid, "errors": errors, "message": message}

    @staticmethod
    def _check_matrix(maze, errors):
        if not np.issubdtype(maze.dtype, np.integer):
            errors.append(f"incorrect data type: expected integer matrix, got dtype {maze.dtype}")
            return False
        if maze.ndim != 2:
            errors.append(f"incorrect shape: expected 2-D matrix, got {maze.ndim}-D with shape {maze.shape}")
            return False
        if maze.size == 0:
            errors.append("empty maze matrix")
            return False
        invalid = ~np.isin(maze, (0, 1))
        if invalid.any():
            bad_values = np.unique(maze[invalid])[:5].tolist()
            errors.append(
                "invalid values: maze may contain only 0 and 1, found "
                f"{int(invalid.sum())} invalid cell(s), e.g. values {bad_values}"
            )
            return False
        return True

    @staticmethod
    def _check_point(maze, point, name, errors):
        try:
            coord = parse_coordinate(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        if not in_bounds(maze.shape, coord):
            errors.append(f"{name} {list(coord)} is out of bounds for maze shape {maze.shape}")
            return None
        if maze[coord] != PATH:
            errors.append(f"{name} {list(coord)} is a wall (value 1)")
            return None
        return coord
