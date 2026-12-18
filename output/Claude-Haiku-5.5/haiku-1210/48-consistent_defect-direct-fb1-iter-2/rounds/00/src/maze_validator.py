"""Maze format and solvability validation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    bfs_distances,
    check_in_bounds,
    parse_point,
    passable_grid,
)


class MazeValidator:
    """Validates maze matrices and optional start/end reachability."""

    def validate(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Validate a maze.

        Detects: non-ndarray input, empty matrices, wrong dimensions, non-integer
        dtypes, values other than 0/1, invalid or wall start/end points, and
        end points not reachable from the start point.

        Returns:
            dict with valid (bool), errors (list of str) and message (str).
        """
        errors: List[str] = []

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._result(errors)
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._result(errors)
        if maze_matrix.ndim != 2:
            errors.append(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
        if maze_matrix.dtype.kind not in "iu":
            errors.append(f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}")
        if maze_matrix.dtype.kind in "biuf" and maze_matrix.size > 0:
            invalid = ~np.isin(maze_matrix, (0, 1))
            if invalid.any():
                bad_values = np.unique(maze_matrix[invalid])[:5].tolist()
                errors.append(
                    f"maze_matrix contains {int(invalid.sum())} value(s) other than 0 and 1 "
                    f"(examples: {bad_values})"
                )
        if errors:
            return self._result(errors)

        rows, cols = maze_matrix.shape
        start: Optional[tuple] = None
        end: Optional[tuple] = None

        if start_point is not None:
            start = self._check_point(maze_matrix, start_point, "start_point", errors)
        if end_point is not None:
            end = self._check_point(maze_matrix, end_point, "end_point", errors)

        if start is not None and end is not None and not errors:
            dist = bfs_distances(passable_grid(maze_matrix), rows, cols, start)
            if end not in dist:
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)} "
                    "(maze is disconnected)"
                )
        return self._result(errors)

    @staticmethod
    def _check_point(maze: np.ndarray, point: Any, name: str, errors: List[str]):
        try:
            coord = parse_point(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        rows, cols = maze.shape
        try:
            check_in_bounds(coord, rows, cols, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        if maze[coord[0], coord[1]] != PATH_VALUE:
            errors.append(f"{name} {list(coord)} is a wall")
            return None
        return coord

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        valid = not errors
        message = "Maze is valid." if valid else "; ".join(errors)
        return {"valid": valid, "errors": errors, "message": message}
