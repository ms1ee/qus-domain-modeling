"""Maze format and reachability validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.base import normalize_point
from algorithms.bfs_solver import BFSSolver


class MazeValidator:
    """Validates maze matrices and optional start/end reachability."""

    def validate(
        self, maze_matrix: Any, start_point: Any = None, end_point: Any = None
    ) -> Dict[str, Any]:
        """Validate a maze.

        Returns {"valid": bool, "error_messages": list[str]}.
        """
        try:
            return self._validate(maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - keep API non-crashing
            return self._result(False, [f"unexpected validation error: {exc}"])

    @staticmethod
    def _result(valid: bool, errors: List[str]) -> Dict[str, Any]:
        return {"valid": valid, "error_messages": errors}

    def _validate(self, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        errors: List[str] = []

        if maze_matrix is None:
            return self._result(False, ["maze_matrix is None"])
        if not isinstance(maze_matrix, np.ndarray):
            return self._result(
                False,
                [f"incorrect data type: expected numpy.ndarray, got {type(maze_matrix).__name__}"],
            )
        if maze_matrix.size == 0:
            return self._result(False, ["maze matrix is empty"])
        if maze_matrix.ndim != 2:
            return self._result(
                False,
                [f"incorrect shape {maze_matrix.shape}: maze must be 2-dimensional"],
            )
        if not (np.issubdtype(maze_matrix.dtype, np.integer) or maze_matrix.dtype == np.bool_):
            return self._result(
                False,
                [f"incorrect data type {maze_matrix.dtype}: expected an integer dtype (uint8 recommended)"],
            )

        invalid_mask = ~np.isin(maze_matrix, (0, 1))
        if invalid_mask.any():
            invalid_values = np.unique(maze_matrix[invalid_mask]).tolist()
            errors.append(
                f"maze contains values other than 0 and 1: {invalid_values[:10]}"
            )
            return self._result(False, errors)

        start: Optional[tuple] = None
        end: Optional[tuple] = None
        if start_point is not None:
            start, err = normalize_point(start_point, maze_matrix.shape, "start_point")
            if err:
                errors.append(err)
        if end_point is not None:
            end, err = normalize_point(end_point, maze_matrix.shape, "end_point")
            if err:
                errors.append(err)
        if errors:
            return self._result(False, errors)

        if start is not None and int(maze_matrix[start]) == 1:
            errors.append(f"start_point {list(start)} is a wall")
        if end is not None and int(maze_matrix[end]) == 1:
            errors.append(f"end_point {list(end)} is a wall")
        if errors:
            return self._result(False, errors)

        if start is not None and end is not None:
            result = BFSSolver().solve(maze_matrix, list(start), list(end))
            if result.error:
                errors.append(result.error)
            elif not result.found:
                errors.append(
                    f"end point {list(end)} is not reachable from start point {list(start)}"
                )

        return self._result(not errors, errors)
