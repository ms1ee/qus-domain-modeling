"""Maze matrix and endpoint validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.base import (
    Node,
    open_cells_connected,
    parse_point,
    reachable_open_cells,
)
from config import PATH, WALL


class MazeValidator:
    """Checks maze matrices for format errors, connectivity and endpoints.

    Attributes:
        strict_mode: When True the outer border must consist of walls
            (except at the start and end points).
    """

    def __init__(self, strict_mode: bool = False) -> None:
        self.strict_mode = bool(strict_mode)

    def check_format(self, maze_matrix: Any) -> Tuple[Optional[np.ndarray], List[str]]:
        """Check only the structural format of a maze matrix.

        Returns:
            Tuple (uint8 matrix or None, list of error messages).
        """
        if maze_matrix is None:
            return None, ["maze matrix is None"]
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            return None, [f"maze matrix cannot be converted to an array: {exc}"]
        if arr.size == 0:
            return None, ["maze matrix is empty"]
        if arr.dtype.kind not in ("b", "i", "u", "f"):
            return None, [f"maze matrix contains non-numeric data (dtype {arr.dtype})"]
        if arr.ndim != 2:
            return None, [f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions"]
        invalid = np.unique(arr[~np.isin(arr, (PATH, WALL))])
        if invalid.size:
            return None, [
                f"maze matrix contains invalid values {invalid.tolist()[:10]} "
                "(only 0 for path and 1 for wall are allowed)"
            ]
        return arr.astype(np.uint8), []

    def validate(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Fully validate a maze and optional endpoints.

        Returns:
            Dictionary with key "valid" (bool), "errors" (list of messages)
            and "error_messages" (same list).
        """
        grid, errors = self.check_format(maze_matrix)
        if grid is None:
            return self._result(errors)

        start: Optional[Node] = None
        end: Optional[Node] = None
        if start_point is not None:
            start, err = self._check_point(grid, start_point, "start_point")
            if err:
                errors.append(err)
        if end_point is not None:
            end, err = self._check_point(grid, end_point, "end_point")
            if err:
                errors.append(err)

        open_count = int(np.count_nonzero(grid == PATH))
        if open_count == 0:
            errors.append("maze has no open (path) cells")
        elif not open_cells_connected(grid):
            first = np.argwhere(grid == PATH)[0]
            reach = reachable_open_cells(grid, (int(first[0]), int(first[1])))
            unreachable = open_count - len(reach)
            errors.append(
                f"maze is disconnected: {unreachable} open cell(s) cannot be reached "
                "from the other open cells"
            )

        if start is not None and end is not None:
            if end not in reachable_open_cells(grid, start):
                errors.append(f"end point {list(end)} is unreachable from start point {list(start)}")

        if self.strict_mode:
            errors.extend(self._strict_border_errors(grid, start, end))

        return self._result(errors)

    def _check_point(self, grid: np.ndarray, point: Any, name: str):
        try:
            node = parse_point(point, name)
        except ValueError as exc:
            return None, str(exc)
        if not (0 <= node[0] < grid.shape[0] and 0 <= node[1] < grid.shape[1]):
            return None, f"{name} {list(node)} is out of bounds for maze of shape {grid.shape}"
        if grid[node] == WALL:
            return None, f"{name} {list(node)} is a wall"
        return node, None

    @staticmethod
    def _strict_border_errors(grid: np.ndarray, start: Optional[Node], end: Optional[Node]) -> List[str]:
        rows, cols = grid.shape
        allowed = {n for n in (start, end) if n is not None}
        errors = []
        for r in range(rows):
            for c in range(cols):
                if r in (0, rows - 1) or c in (0, cols - 1):
                    if grid[r, c] == PATH and (r, c) not in allowed:
                        errors.append(f"strict mode: open border cell at {[r, c]}")
                        if len(errors) >= 5:
                            return errors
        return errors

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        return {"valid": not errors, "errors": errors, "error_messages": list(errors)}
