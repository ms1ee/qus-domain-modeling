"""Maze validation: format, value range, coordinates and connectivity."""

from __future__ import annotations

import warnings
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from algorithms.common import Coord, in_bounds, iter_neighbors, to_coordinate


def reachable(open_mask: np.ndarray, start: Coord, end: Coord) -> bool:
    """Return True if end can be reached from start through open cells."""
    if not open_mask[start] or not open_mask[end]:
        return False
    seen = np.zeros(open_mask.shape, dtype=bool)
    seen[start] = True
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for neighbor in iter_neighbors(open_mask.shape, node):
            if open_mask[neighbor] and not seen[neighbor]:
                seen[neighbor] = True
                queue.append(neighbor)
    return False


def count_open_components(open_mask: np.ndarray) -> int:
    """Count the connected components formed by open cells."""
    seen = np.zeros(open_mask.shape, dtype=bool)
    components = 0
    rows, cols = open_mask.shape
    for row in range(rows):
        for col in range(cols):
            if open_mask[row, col] and not seen[row, col]:
                components += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for neighbor in iter_neighbors(open_mask.shape, node):
                        if open_mask[neighbor] and not seen[neighbor]:
                            seen[neighbor] = True
                            queue.append(neighbor)
    return components


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates.

    Rules:
        * maze_matrix must be a numpy.ndarray (or list/tuple convertible to one).
        * It must be non-empty, 2D, and of numeric (integer or boolean) dtype.
        * Values must be 0 (open) or 1 (wall).
        * start_point / end_point, if given, must be [row, column] integer pairs
          inside the maze and lie on open cells.
        * Optionally, end_point must be reachable from start_point.

    validate(...) returns a dict with keys:
        valid (bool), is_valid (bool, same value), errors (list[str]),
        error_messages (list[str], same content as errors).
    """

    valid_values: List[int] = [0, 1]
    accepted_types = (np.ndarray, list, tuple)

    def validate(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
        check_reachability: bool = True,
    ) -> Dict[str, Any]:
        """Validate inputs and return the validation result dict."""
        errors: List[str] = []
        if maze_matrix is None:
            errors.append("maze_matrix must not be None")
            return self._result(errors)

        if not isinstance(maze_matrix, self.accepted_types):
            errors.append(
                f"maze_matrix has incorrect data type {type(maze_matrix).__name__}; "
                "expected a numpy.ndarray or a 2D list"
            )
            return self._result(errors)

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                maze = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            errors.append(f"maze_matrix cannot be converted to a numpy array: {exc}")
            return self._result(errors)

        if maze.size == 0:
            errors.append("maze_matrix is empty")
            return self._result(errors)
        if maze.ndim != 2:
            errors.append(f"maze_matrix must be 2-dimensional, got {maze.ndim} dimension(s)")
            return self._result(errors)
        if maze.dtype.kind not in "biu":
            if maze.dtype.kind == "f":
                errors.append(f"maze_matrix must have an integer dtype, got {maze.dtype}")
            else:
                errors.append(f"maze_matrix must contain numeric values, got dtype {maze.dtype}")
            return self._result(errors)

        bad_values = [int(v) for v in np.unique(maze) if int(v) not in (0, 1)]
        if bad_values:
            errors.append(
                f"maze_matrix contains invalid values {bad_values[:5]}; "
                "only 0 (open) and 1 (wall) are allowed"
            )
            return self._result(errors)

        start = None
        end = None
        if start_point is not None:
            start, error = self._check_point(maze, start_point, "start_point")
            if error:
                errors.append(error)
        if end_point is not None:
            end, error = self._check_point(maze, end_point, "end_point")
            if error:
                errors.append(error)

        if check_reachability and start is not None and end is not None and not errors:
            if not reachable(maze == 0, start, end):
                errors.append(
                    f"end_point {list(end)} is not reachable from start_point {list(start)}: "
                    "the maze is disconnected between them"
                )
        return self._result(errors)

    def check_connectivity(self, maze_matrix: Any) -> bool:
        """Return True if all open cells of a valid maze form one component."""
        try:
            maze = np.asarray(maze_matrix)
        except (ValueError, TypeError):
            return False
        if maze.ndim != 2 or maze.size == 0:
            return False
        open_mask = maze == 0
        if not open_mask.any():
            return False
        return count_open_components(open_mask) == 1

    @staticmethod
    def _check_point(maze: np.ndarray, point: Any, name: str) -> Tuple[Optional[Coord], Optional[str]]:
        try:
            coord = to_coordinate(point, name)
        except ValueError as exc:
            return None, str(exc)
        if not in_bounds(maze.shape, coord):
            return None, f"{name} {list(coord)} is out of bounds for maze of shape {maze.shape}"
        if maze[coord] != 0:
            return None, f"{name} {list(coord)} lies on a wall cell"
        return coord, None

    @staticmethod
    def _result(errors: List[str]) -> Dict[str, Any]:
        is_valid = not errors
        return {
            "valid": is_valid,
            "is_valid": is_valid,
            "errors": list(errors),
            "error_messages": list(errors),
        }
