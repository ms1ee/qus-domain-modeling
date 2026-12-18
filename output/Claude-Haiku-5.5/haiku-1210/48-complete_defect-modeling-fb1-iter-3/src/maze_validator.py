"""Maze format and endpoint validation."""
from __future__ import annotations

from typing import List, Optional

import numpy as np

from algorithms.common import (
    OPEN_CELL,
    Coordinate,
    count_open_cells,
    is_fully_connected,
    reachable_cells,
    to_coordinate,
)


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates.

    In strict mode the validator also requires that every open passage is
    connected to every other one.
    """

    def __init__(self, strict_mode: bool = True) -> None:
        self.strict_mode = bool(strict_mode)

    def validate(self, maze_matrix, start_point=None, end_point=None) -> dict:
        """Validate a maze and optional endpoints.

        Returns:
            dict with key ``valid`` (bool) and ``error_messages`` (list[str]).
        """
        errors: List[str] = []
        maze = self._check_format(maze_matrix, errors)
        if maze is not None:
            start: Optional[Coordinate] = None
            end: Optional[Coordinate] = None
            if start_point is not None:
                start = self._check_point(maze, start_point, "start_point", errors)
            if end_point is not None:
                end = self._check_point(maze, end_point, "end_point", errors)

            if self.strict_mode and not errors and not is_fully_connected(maze):
                total = count_open_cells(maze)
                first = np.argwhere(maze == OPEN_CELL)[0]
                reach = len(reachable_cells(maze, (int(first[0]), int(first[1]))))
                errors.append(
                    f"Maze is disconnected: {total - reach} open cell(s) are unreachable"
                )

            if start is not None and end is not None and not errors:
                if end not in reachable_cells(maze, start):
                    errors.append(
                        f"No path exists between start_point {list(start)} "
                        f"and end_point {list(end)} (disconnected maze)"
                    )

        return {"valid": not errors, "error_messages": errors}

    @staticmethod
    def _check_format(maze_matrix, errors: List[str]) -> Optional[np.ndarray]:
        """Check type, shape, dtype and value range of the maze matrix."""
        if maze_matrix is None:
            errors.append("Maze matrix is None; expected a 2-D numpy.ndarray or list")
            return None
        if isinstance(maze_matrix, np.ndarray):
            arr = maze_matrix
        elif isinstance(maze_matrix, (list, tuple)):
            try:
                arr = np.array(maze_matrix)
            except (ValueError, TypeError) as exc:
                errors.append(f"Maze matrix cannot be converted to an array: {exc}")
                return None
        else:
            errors.append(
                f"Maze matrix must be a numpy.ndarray or list, got {type(maze_matrix).__name__}"
            )
            return None

        if arr.size == 0:
            errors.append("Maze matrix is empty")
            return None
        if arr.ndim != 2:
            errors.append(f"Maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
            return None
        if arr.dtype == np.bool_ or not np.issubdtype(arr.dtype, np.number):
            errors.append(f"Maze matrix contains non-numeric values (dtype {arr.dtype})")
            return None
        invalid = ~np.isin(arr, [0, 1])
        if np.any(invalid):
            bad = np.unique(arr[invalid])[:5].tolist()
            errors.append(
                f"Maze matrix values must be 0 (open) or 1 (wall); found invalid values {bad}"
            )
            return None
        return arr.astype(np.uint8)

    @staticmethod
    def _check_point(maze: np.ndarray, point, name: str, errors: List[str]) -> Optional[Coordinate]:
        """Check that a [row, column] point is inside the maze and open."""
        try:
            coord = to_coordinate(point, name)
        except TypeError as exc:
            errors.append(str(exc))
            return None
        r, c = coord
        rows, cols = maze.shape
        if not (0 <= r < rows and 0 <= c < cols):
            errors.append(
                f"{name} {list(coord)} is out of bounds for maze of shape ({rows}, {cols})"
            )
            return None
        if int(maze[r, c]) != OPEN_CELL:
            errors.append(f"{name} {list(coord)} is a wall cell")
            return None
        return coord
