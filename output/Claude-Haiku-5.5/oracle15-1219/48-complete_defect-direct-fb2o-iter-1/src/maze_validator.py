"""Maze matrix and coordinate validation utilities."""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from config import NEIGHBOR_OFFSETS, PATH, WALL

Cell = Tuple[int, int]


def coerce_maze(maze_matrix: Any) -> np.ndarray:
    """Convert input into a validated 2-D uint8 maze matrix.

    The maze must hold integer (or boolean) cell values that are exactly 0
    (path) or 1 (wall). Floating-point and complex arrays are rejected even if
    their values happen to be 0 or 1, because the maze format is integer-based.

    Args:
        maze_matrix: A numpy.ndarray or nested list of 0/1 values.

    Returns:
        A new numpy.ndarray with dtype uint8 containing only 0 (path) and 1 (wall).

    Raises:
        TypeError: If the input type or dtype is not an integer/boolean type.
        ValueError: If the matrix is None, empty, not 2-D, or has values other than 0/1.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, list):
        try:
            arr = np.array(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    else:
        raise TypeError(
            f"maze matrix must be a numpy.ndarray or a nested list, got {type(maze_matrix).__name__}"
        )
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    if not np.issubdtype(arr.dtype, np.integer):
        raise TypeError(
            f"maze matrix must have an integer dtype with values 0 (path) and 1 (wall), got dtype {arr.dtype}"
        )
    if not np.isin(arr, (WALL, PATH)).all():
        raise ValueError("maze matrix values must be only 0 (path) or 1 (wall)")
    return arr.astype(np.uint8)


def normalize_point(point: Any, shape: Sequence[int], name: str = "point") -> Cell:
    """Validate a [row, column] coordinate against a matrix shape.

    Args:
        point: A list, tuple or numpy array with two integer entries.
        shape: The (rows, cols) shape of the maze.
        name: Label used in error messages.

    Returns:
        The coordinate as a tuple ``(row, column)`` of Python ints.

    Raises:
        TypeError: If the point is not a sequence or does not hold integers.
        ValueError: If the point does not have two entries or is out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict, set)) or not isinstance(point, (list, tuple, np.ndarray)):
        raise TypeError(
            f"{name} must be a [row, column] list, tuple or numpy array, got {type(point).__name__}"
        )
    arr = np.asarray(point)
    if arr.shape != (2,):
        raise ValueError(f"{name} must contain exactly two coordinates [row, column], got shape {arr.shape}")
    if not np.issubdtype(arr.dtype, np.integer):
        raise TypeError(f"{name} coordinates must be integers, got dtype {arr.dtype}")
    row, col = int(arr[0]), int(arr[1])
    rows, cols = int(shape[0]), int(shape[1])
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for a maze of shape ({rows}, {cols})"
        )
    return row, col


def _open_list(grid: Any) -> List[List[bool]]:
    """Return a nested list of booleans that is True where the cell is open."""
    return (np.asarray(grid) == PATH).tolist()


def _flood_fill(open_list: List[List[bool]], start: Cell) -> Set[Cell]:
    """Return every open cell reachable from ``start`` (4-connectivity)."""
    rows = len(open_list)
    cols = len(open_list[0])
    seen: Set[Cell] = {start}
    stack = [start]
    while stack:
        r, c = stack.pop()
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and open_list[nr][nc] and (nr, nc) not in seen:
                seen.add((nr, nc))
                stack.append((nr, nc))
    return seen


def is_reachable(maze_matrix: Any, start: Cell, end: Cell) -> bool:
    """Return True if ``end`` can be reached from ``start`` through open cells."""
    open_list = _open_list(maze_matrix)
    return tuple(end) in _flood_fill(open_list, tuple(start))


def count_open_components(maze_matrix: Any) -> int:
    """Count the number of connected regions formed by open cells."""
    open_list = _open_list(maze_matrix)
    rows = len(open_list)
    cols = len(open_list[0])
    remaining: Set[Cell] = {(r, c) for r in range(rows) for c in range(cols) if open_list[r][c]}
    components = 0
    while remaining:
        start = next(iter(remaining))
        remaining -= _flood_fill(open_list, start)
        components += 1
    return components


class MazeValidator:
    """Validates maze matrices and optional start/end coordinates."""

    def validate(
        self,
        maze_matrix: Any,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Validate a maze and optionally its start and end points.

        Args:
            maze_matrix: The maze to check (numpy.ndarray or nested list).
            start_point: Optional [row, column] starting coordinate.
            end_point: Optional [row, column] ending coordinate.

        Returns:
            A dictionary with keys:
              valid (bool): overall success/failure status.
              errors (list[str]): clear descriptions of every problem found.
              warnings (list[str]): non-fatal observations such as disconnected regions.
              message (str): short summary.
              is_connected (bool): True when all open cells form one region.
        """
        try:
            grid = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._result(False, [f"invalid maze matrix: {exc}"], [], False)

        errors: List[str] = []
        warnings: List[str] = []
        start: Optional[Cell] = None
        end: Optional[Cell] = None

        if start_point is not None:
            try:
                start = normalize_point(start_point, grid.shape, "start_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
            else:
                if grid[start] == WALL:
                    errors.append(f"start_point [{start[0]}, {start[1]}] lies on a wall")

        if end_point is not None:
            try:
                end = normalize_point(end_point, grid.shape, "end_point")
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
            else:
                if grid[end] == WALL:
                    errors.append(f"end_point [{end[0]}, {end[1]}] lies on a wall")

        if start is not None and end is not None and not errors:
            if not is_reachable(grid, start, end):
                errors.append(
                    f"end_point [{end[0]}, {end[1]}] is not reachable from start_point "
                    f"[{start[0]}, {start[1]}]: the maze is disconnected"
                )

        components = count_open_components(grid)
        if components == 0:
            warnings.append("maze contains no open cells")
        elif components > 1:
            warnings.append(f"maze has {components} disconnected open regions")

        return self._result(not errors, errors, warnings, components == 1)

    @staticmethod
    def _result(valid: bool, errors: List[str], warnings: List[str], is_connected: bool) -> Dict[str, Any]:
        if valid:
            message = "Validation passed"
        else:
            message = "; ".join(errors)
        return {
            "valid": bool(valid),
            "errors": errors,
            "warnings": warnings,
            "message": message,
            "is_connected": bool(is_connected),
        }
