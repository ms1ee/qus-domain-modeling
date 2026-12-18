"""Shared result type and input helpers for the maze generators and solvers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from utils.grid import is_integer, normalize_point

MIN_MAZE_SIZE = 3


@dataclass
class SolveResult:
    """Outcome of one pathfinding run.

    path_length is the number of coordinates in the path (start and end included).
    """

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False


def validate_size(size) -> int:
    """Validate a maze size argument and return it as int.

    Raises:
        ValueError: if size is not an integer or is smaller than MIN_MAZE_SIZE.
    """
    if not is_integer(size):
        raise ValueError(f"size must be an integer, got {type(size).__name__}")
    if size < MIN_MAZE_SIZE:
        raise ValueError(f"size must be at least {MIN_MAZE_SIZE}, got {size}")
    return int(size)


def cell_grid_size(size: int) -> int:
    """Number of logical cells per side for a maze matrix of the given size."""
    return (size + 1) // 2


def snap_to_cell(point, size: int) -> Tuple[int, int]:
    """Validate a start point for generation and snap it onto a cell position.

    Cells live at even matrix coordinates. Odd coordinates are moved to the
    enclosing cell (r // 2 * 2), so [0, 0] is always preserved.

    Raises:
        ValueError: if the point is malformed or outside the maze bounds.
    """
    r, c = normalize_point(point, "start_point")
    if not (0 <= r < size and 0 <= c < size):
        raise ValueError(
            f"start_point {[r, c]} is out of bounds for maze size {size}"
        )
    cells = cell_grid_size(size)
    return min(r // 2, cells - 1) * 2, min(c // 2, cells - 1) * 2


def validate_endpoints(maze, start_point, end_point):
    """Validate start/end points against a binary maze.

    Returns:
        Tuple of (start, end) as (row, col) tuples of Python ints.

    Raises:
        ValueError: if a point is malformed, out of bounds, or a wall.
    """
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    rows, cols = maze.shape
    for name, (r, c) in (("start_point", start), ("end_point", end)):
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(
                f"{name} {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
            )
        if maze[r, c] != 0:
            raise ValueError(
                f"{name} {[r, c]} is a wall (value 1); it must be a path cell (value 0)"
            )
    return start, end


def reconstruct_path(parent: Dict[Tuple[int, int], Optional[Tuple[int, int]]],
                     end: Tuple[int, int]) -> List[List[int]]:
    """Rebuild the start-to-end path from a parent map."""
    path: List[List[int]] = []
    node: Optional[Tuple[int, int]] = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def make_result(found: bool, parent, end, explored: int, elapsed: float) -> SolveResult:
    """Build a SolveResult from the outcome of a search."""
    if not found:
        return SolveResult(path=[], nodes_explored=explored, search_time=elapsed,
                           path_length=0, found=False)
    path = reconstruct_path(parent, end)
    return SolveResult(path=path, nodes_explored=explored, search_time=elapsed,
                       path_length=len(path), found=True)
