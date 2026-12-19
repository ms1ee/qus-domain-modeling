"""Maze format and reachability validation."""

from typing import Any, Dict, List

import numpy as np

from algorithms.common import bfs_distances, to_point
from config import PATH_VALUE, WALL_VALUE


class MazeValidator:
    """Check maze matrices and optional start/end points."""

    def validate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Return {'valid': bool, 'errors': [...], 'error_message': str}."""
        errors: List[str] = []

        if not isinstance(maze_matrix, np.ndarray):
            errors.append("maze_matrix must be a numpy.ndarray")
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._result(errors)
        if maze_matrix.ndim != 2:
            errors.append(
                f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
            )
            return self._result(errors)
        if maze_matrix.dtype.kind not in ("i", "u"):
            errors.append(f"maze_matrix has incorrect data type {maze_matrix.dtype}; integer type required")
            return self._result(errors)
        invalid = ~np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE))
        if invalid.any():
            bad_values = sorted({int(v) for v in np.unique(maze_matrix[invalid])})[:5]
            errors.append(f"maze_matrix contains values other than 0 and 1 (e.g. {bad_values})")
            return self._result(errors)

        maze = maze_matrix
        start = self._check_point(maze, start_point, "start_point", errors)
        end = self._check_point(maze, end_point, "end_point", errors)

        if start is not None and end is not None:
            reachable = bfs_distances(maze, start)
            if end not in reachable:
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )
        return self._result(errors)

    @staticmethod
    def _check_point(maze, point, name, errors):
        if point is None:
            return None
        try:
            coord = to_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        rows, cols = maze.shape
        if not (0 <= coord[0] < rows and 0 <= coord[1] < cols):
            errors.append(f"{name} {list(coord)} is out of bounds for maze shape {maze.shape}")
            return None
        if int(maze[coord]) != PATH_VALUE:
            errors.append(f"{name} {list(coord)} is a wall, not a path cell")
            return None
        return coord

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        return {
            "valid": not errors,
            "errors": list(errors),
            "error_message": "; ".join(errors),
        }
