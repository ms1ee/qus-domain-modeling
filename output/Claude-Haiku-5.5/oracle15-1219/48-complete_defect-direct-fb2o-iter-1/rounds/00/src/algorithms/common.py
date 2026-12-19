"""Shared helpers for maze generation and pathfinding algorithms."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from config import MIN_MAZE_SIZE, NEIGHBOR_OFFSETS, PATH
from maze_validator import coerce_maze, normalize_point

Cell = Tuple[int, int]


def resolve_maze_size(size: Any) -> Tuple[int, int]:
    """Return the (height, width) of the maze matrix for a requested size.

    The matrix dimensions are always odd so that cells sit on even indices and
    walls occupy the odd indices between them. Even requests are increased by one.

    Args:
        size: An integer (square maze) or a (rows, cols) pair.

    Returns:
        A tuple (height, width) of odd integers.

    Raises:
        TypeError: If size is not an integer or an integer pair.
        ValueError: If any dimension is smaller than MIN_MAZE_SIZE.
    """
    if isinstance(size, bool):
        raise TypeError("maze size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        values = list(size)
        if any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) for v in values):
            raise TypeError("maze size entries must be integers")
        rows, cols = int(values[0]), int(values[1])
    else:
        raise TypeError("maze size must be an integer or a (rows, cols) pair")
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE} in each dimension, got ({rows}, {cols})"
        )
    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols


def cell_grid_shape(height: int, width: int) -> Tuple[int, int]:
    """Return the number of logical cells along each matrix dimension."""
    return (height + 1) // 2, (width + 1) // 2


def resolve_start_cell(start_point: Any, height: int, width: int) -> List[int]:
    """Validate a start point and snap it to the cell grid (even coordinates).

    Args:
        start_point: A [row, column] coordinate, or None for [0, 0].
        height: Matrix height.
        width: Matrix width.

    Returns:
        The snapped start coordinate as a list [row, column].

    Raises:
        TypeError, ValueError: If the coordinate is malformed or out of bounds.
    """
    if start_point is None:
        return [0, 0]
    row, col = normalize_point(start_point, (height, width), "start_point")
    return [row - row % 2, col - col % 2]


def prepare_search_inputs(
    maze_matrix: Any,
    start_point: Any,
    end_point: Any,
) -> Tuple[List[List[bool]], Cell, Cell]:
    """Validate pathfinding inputs and build an open-cell lookup grid.

    Args:
        maze_matrix: The maze (0 = path, 1 = wall).
        start_point: [row, column] starting coordinate.
        end_point: [row, column] ending coordinate.

    Returns:
        A tuple (open_grid, start, end) where open_grid is a nested list of
        booleans, and start/end are (row, column) tuples.

    Raises:
        TypeError, ValueError: With a descriptive message if inputs are invalid.
    """
    grid = coerce_maze(maze_matrix)
    start = normalize_point(start_point, grid.shape, "start_point")
    end = normalize_point(end_point, grid.shape, "end_point")
    if grid[start] != PATH:
        raise ValueError(f"start_point [{start[0]}, {start[1]}] lies on a wall")
    if grid[end] != PATH:
        raise ValueError(f"end_point [{end[0]}, {end[1]}] lies on a wall")
    open_grid = (grid == PATH).tolist()
    return open_grid, start, end


def open_neighbors(open_grid: List[List[bool]], node: Cell) -> List[Cell]:
    """Return the open 4-connected neighbours of ``node``."""
    rows = len(open_grid)
    cols = len(open_grid[0])
    r, c = node
    result: List[Cell] = []
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_grid[nr][nc]:
            result.append((nr, nc))
    return result


def reconstruct_path(parent: Dict[Cell, Optional[Cell]], end: Cell) -> List[Cell]:
    """Rebuild the path from start to ``end`` by following parent links."""
    path: List[Cell] = []
    node: Optional[Cell] = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def build_search_result(
    algorithm: str,
    found: bool,
    path: Iterable[Cell],
    explored: int,
    elapsed: float,
) -> Dict[str, Any]:
    """Build the standard result dictionary returned by every solver."""
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "success": True,
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": len(path_list),
        "search_time": float(elapsed),
        "error": None,
    }


def error_result(algorithm: str, message: str) -> Dict[str, Any]:
    """Build the standard failure dictionary returned by solvers."""
    return {
        "success": False,
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "error": message,
    }
