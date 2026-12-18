"""Maze format and reachability validation.

Checks performed:
    * matrix is a numpy.ndarray, 2-dimensional and non-empty;
    * matrix has an integer (or bool) data type;
    * all values are 0 (path) or 1 (wall);
    * optional start/end points are well formed, in bounds and open;
    * optional start/end points are mutually reachable.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms import bfs_solver
from algorithms.common import parse_coordinate
from config import PATH, WALL


class MazeValidator:
    """Validate maze matrices and their endpoints."""

    def __init__(self) -> None:
        self.valid_values: List[int] = [PATH, WALL]

    def validate(
        self, maze_matrix: Any, start_point: Any = None, end_point: Any = None
    ) -> Dict[str, Any]:
        """Validate a maze.

        Returns:
            dict with ``valid`` (bool), ``is_valid`` (bool, same value),
            ``error_messages`` (list of str) and ``error`` (joined message or
            None).
        """
        errors: List[str] = []
        if self._check_matrix(maze_matrix, errors):
            start: Optional[Tuple[int, int]] = None
            end: Optional[Tuple[int, int]] = None
            if start_point is not None:
                start = self._check_point(maze_matrix, start_point, "start_point", errors)
            if end_point is not None:
                end = self._check_point(maze_matrix, end_point, "end_point", errors)
            if start is not None and end is not None and not errors:
                reachable = bfs_solver.solve(maze_matrix, start, end)["found_solution"]
                if not reachable:
                    errors.append(
                        f"end_point {list(end)} is not reachable from start_point {list(start)}"
                    )

        is_valid = not errors
        return {
            "valid": is_valid,
            "is_valid": is_valid,
            "error_messages": errors,
            "error": "; ".join(errors) if errors else None,
        }

    # ------------------------------------------------------------------
    @staticmethod
    def _check_matrix(maze: Any, errors: List[str]) -> bool:
        if maze is None:
            errors.append("maze_matrix is None; a numpy.ndarray is required")
            return False
        if not isinstance(maze, np.ndarray):
            errors.append(
                "incorrect data type: maze_matrix must be a numpy.ndarray, "
                f"got {type(maze).__name__}"
            )
            return False
        if maze.ndim != 2:
            errors.append(
                f"incorrect shape: maze_matrix must be 2-dimensional, got shape {maze.shape}"
            )
            return False
        if maze.size == 0:
            errors.append(f"empty maze: maze_matrix of shape {maze.shape} contains no cells")
            return False
        if not (np.issubdtype(maze.dtype, np.integer) or maze.dtype == np.bool_):
            errors.append(
                f"incorrect data type: expected an integer matrix, got {maze.dtype}"
            )
            return False
        invalid = [v for v in np.unique(maze).tolist() if v not in (PATH, WALL)]
        if invalid:
            errors.append(
                f"invalid values {invalid[:10]} found; only 0 (path) and 1 (wall) are allowed"
            )
            return False
        return True

    @staticmethod
    def _check_point(
        maze: np.ndarray, point: Any, name: str, errors: List[str]
    ) -> Optional[Tuple[int, int]]:
        try:
            row, col = parse_coordinate(point, name)
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
            return None
        height, width = maze.shape
        if not (0 <= row < height and 0 <= col < width):
            errors.append(
                f"{name} {[row, col]} is out of bounds for maze shape {maze.shape}"
            )
            return None
        if maze[row, col] != PATH:
            errors.append(f"{name} {[row, col]} is a wall cell")
            return None
        return row, col
