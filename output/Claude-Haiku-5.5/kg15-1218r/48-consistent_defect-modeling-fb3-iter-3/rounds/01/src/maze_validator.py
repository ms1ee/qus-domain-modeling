"""Maze format and reachability validation."""

from __future__ import annotations

from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from algorithms.common import coerce_point, is_integer_like, iter_open_neighbors

Point = Tuple[int, int]


def reachable_cells(maze: np.ndarray, start: Point) -> Set[Point]:
    """Return every path cell reachable from ``start`` (4-connectivity)."""
    seen: Set[Point] = {start}
    queue: deque = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in iter_open_neighbors(maze, node):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return seen


def count_path_components(maze: np.ndarray) -> int:
    """Count connected components of path cells (value 0)."""
    open_mask = np.asarray(maze) == 0
    seen = np.zeros(open_mask.shape, dtype=bool)
    components = 0
    for r, c in np.argwhere(open_mask):
        if seen[r, c]:
            continue
        components += 1
        seen[r, c] = True
        stack: List[Point] = [(int(r), int(c))]
        while stack:
            node = stack.pop()
            for neighbor in iter_open_neighbors(maze, node):
                if not seen[neighbor]:
                    seen[neighbor] = True
                    stack.append(neighbor)
    return components


def find_removable_walls(maze: np.ndarray) -> List[Point]:
    """Interior walls (1) with path cells on both sides horizontally or vertically."""
    rows, cols = maze.shape
    if rows < 3 or cols < 3:
        return []
    is_wall = maze[1:-1, 1:-1] == 1
    horizontal = (maze[1:-1, :-2] == 0) & (maze[1:-1, 2:] == 0)
    vertical = (maze[:-2, 1:-1] == 0) & (maze[2:, 1:-1] == 0)
    mask = is_wall & (horizontal | vertical)
    return [(int(r) + 1, int(c) + 1) for r, c in np.argwhere(mask)]


class MazeValidator:
    """Checks maze matrices and optional start/end points."""

    def __init__(self, strict_mode: bool = False) -> None:
        self.name = "MazeValidator"
        self.strict_mode = bool(strict_mode)

    def validate(
        self,
        maze_matrix: Any,
        start_point: Optional[Sequence[int]] = None,
        end_point: Optional[Sequence[int]] = None,
    ) -> Dict[str, Any]:
        """Validate a maze.

        Checks: ndarray type, non-empty, 2-D shape, integer dtype (uint8 in
        strict mode), values only 0/1, start/end coordinates inside the maze
        and on path cells, and reachability from start to end.

        Returns:
            dict with keys valid (bool), is_valid (bool), error_messages (list[str]).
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
            errors.append(
                f"maze_matrix has incorrect shape {maze_matrix.shape}; a 2-dimensional matrix is required"
            )
            return self._result(errors)

        numeric = is_integer_like(maze_matrix.dtype)
        if not numeric:
            errors.append(
                f"maze_matrix has incorrect data type {maze_matrix.dtype}; an integer data type is required"
            )
        elif self.strict_mode and maze_matrix.dtype != np.uint8:
            errors.append(f"strict mode requires dtype uint8, got {maze_matrix.dtype}")

        values_ok = True
        if numeric:
            invalid_mask = ~np.isin(maze_matrix, (0, 1))
            if invalid_mask.any():
                values_ok = False
                sample = np.unique(maze_matrix[invalid_mask])[:5].tolist()
                errors.append(
                    f"maze_matrix contains invalid values {sample}; only 0 (path) and 1 (wall) are allowed"
                )

        start = self._check_point(start_point, "start_point", maze_matrix.shape, errors)
        end = self._check_point(end_point, "end_point", maze_matrix.shape, errors)

        if numeric and values_ok:
            for point, name in ((start, "start_point"), (end, "end_point")):
                if point is not None and maze_matrix[point] != 0:
                    errors.append(f"{name} {list(point)} is a wall (value 1)")
            if (
                start is not None
                and end is not None
                and maze_matrix[start] == 0
                and maze_matrix[end] == 0
            ):
                if end not in reachable_cells(maze_matrix, start):
                    errors.append(
                        f"end_point {list(end)} is not reachable from start_point {list(start)}; the maze is disconnected"
                    )
        return self._result(errors)

    @staticmethod
    def _check_point(point, name: str, shape, errors: List[str]) -> Optional[Point]:
        if point is None:
            return None
        try:
            coord = coerce_point(point, name)
        except ValueError as exc:
            errors.append(str(exc))
            return None
        rows, cols = shape
        if not (0 <= coord[0] < rows and 0 <= coord[1] < cols):
            errors.append(
                f"{name} {list(coord)} is out of bounds for maze of shape ({rows}, {cols})"
            )
            return None
        return coord

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        is_valid = not errors
        return {"valid": is_valid, "is_valid": is_valid, "error_messages": errors}
