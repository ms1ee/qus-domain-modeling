"""Maze format and connectivity validation."""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np

from algorithms.common import bfs_distances


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def __init__(self) -> None:
        self.is_valid = False
        self.error_messages: List[str] = []

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze.

        Checks: ndarray type, integer dtype, 2-D shape, non-empty, values only
        0/1, start/end coordinates within bounds and on path cells, and that the
        end is reachable from the start (when both points are given).

        Returns {"valid": bool, "error_messages": list[str]}.
        """
        errors: List[str] = []

        if not isinstance(maze_matrix, np.ndarray):
            errors.append(
                f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
            )
            return self._finish(errors)
        if maze_matrix.size == 0:
            errors.append("maze_matrix is empty")
            return self._finish(errors)
        if maze_matrix.ndim != 2:
            errors.append(
                f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s) "
                f"with shape {maze_matrix.shape}"
            )
            return self._finish(errors)

        matrix_ok = True
        if maze_matrix.dtype.kind not in "biu":
            errors.append(
                f"maze_matrix has an incorrect data type {maze_matrix.dtype}; integer values required"
            )
            matrix_ok = False
        else:
            values = np.unique(maze_matrix).tolist()
            bad = [v for v in values if v not in (0, 1)]
            if bad:
                errors.append(
                    f"maze_matrix contains values other than 0 and 1: {bad[:5]}"
                )
                matrix_ok = False

        rows, cols = maze_matrix.shape
        start = end = None
        if start_point is not None:
            start, msg = self._parse_point(start_point, rows, cols, "start_point")
            if msg:
                errors.append(msg)
        if end_point is not None:
            end, msg = self._parse_point(end_point, rows, cols, "end_point")
            if msg:
                errors.append(msg)

        if matrix_ok:
            if start is not None and maze_matrix[start] != 0:
                errors.append(f"start_point {list(start)} is a wall")
                start = None
            if end is not None and maze_matrix[end] != 0:
                errors.append(f"end_point {list(end)} is a wall")
                end = None
            if start is not None and end is not None:
                reachable = bfs_distances(maze_matrix, start)
                if end not in reachable:
                    errors.append(
                        f"end_point {list(end)} is not reachable from start_point {list(start)}"
                    )

        return self._finish(errors)

    @staticmethod
    def _parse_point(point, rows: int, cols: int, name: str) -> Tuple[Optional[Tuple[int, int]], Optional[str]]:
        if isinstance(point, np.ndarray):
            point = point.tolist()
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            return None, f"{name} must be a coordinate pair [row, column]"
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in point):
            return None, f"{name} coordinates must be integers"
        r, c = point
        if not (0 <= r < rows and 0 <= c < cols):
            return None, f"{name} {[r, c]} is out of bounds for a {rows}x{cols} maze"
        return (r, c), None

    def _finish(self, errors: List[str]) -> dict:
        self.error_messages = list(errors)
        self.is_valid = not errors
        return {"valid": self.is_valid, "error_messages": list(errors)}
