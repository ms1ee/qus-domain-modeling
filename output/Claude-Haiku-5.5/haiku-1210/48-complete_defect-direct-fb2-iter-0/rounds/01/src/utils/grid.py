"""Shared grid utilities for the maze project.

Coordinates use the uniform [row, column] convention. Internally coordinates
are represented as ``(row, col)`` tuples of Python ints. Maze matrices are
2-D numpy arrays where 0 is an open passage and 1 is a wall.
"""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

WALL: int = 1
OPEN: int = 0
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
CELL_OFFSETS = ((-2, 0), (2, 0), (0, -2), (0, 2))

Coord = Tuple[int, int]
Grid = List[List[int]]


def parse_point(point: Any, name: str = "point") -> Coord:
    """Convert a [row, column] point (list, tuple or ndarray) into a tuple of ints.

    Raises:
        TypeError: If the point is not a sequence of two integers.
        ValueError: If the point does not contain exactly two values.
    """
    if point is None:
        raise TypeError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(
            f"{name} must be a [row, column] list, got {type(point).__name__}"
        )
    if len(point) != 2:
        raise ValueError(
            f"{name} must contain exactly 2 values [row, column], got {len(point)}"
        )
    values: List[int] = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        values.append(int(value))
    return values[0], values[1]


def analyze_matrix(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises:
        TypeError: If the matrix is None, cannot be converted, or is non-numeric.
        ValueError: If the matrix is empty, not 2-D, or has values other than 0/1.
    """
    if maze_matrix is None:
        raise TypeError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze matrix could not be converted to an array: {exc}") from exc
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    invalid = ~np.isin(arr, (0, 1))
    if np.any(invalid):
        bad_value = arr[invalid][0]
        raise ValueError(
            f"maze matrix values must be 0 (open) or 1 (wall); found "
            f"{int(np.count_nonzero(invalid))} invalid value(s), e.g. {bad_value}"
        )
    return arr.astype(np.uint8)


def check_point_in_maze(maze: np.ndarray, coord: Coord, name: str) -> None:
    """Ensure a coordinate is inside the maze and on an open cell.

    Raises:
        ValueError: If the coordinate is out of bounds or lies on a wall.
    """
    rows, cols = maze.shape
    r, c = coord
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {list(coord)} is out of bounds for maze of shape {rows}x{cols}"
        )
    if int(maze[r, c]) == WALL:
        raise ValueError(f"{name} {list(coord)} is a wall, it must be an open cell")


def prepare_search_inputs(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[np.ndarray, Coord, Coord]:
    """Validate maze, start and end for a search and return normalized values."""
    maze = analyze_matrix(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_point_in_maze(maze, start, "start_point")
    check_point_in_maze(maze, end, "end_point")
    return maze, start, end


def open_neighbors(grid: Grid, coord: Coord) -> List[Coord]:
    """Return the 4-connected open neighbours of a coordinate."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    r, c = coord
    result: List[Coord] = []
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] == OPEN:
            result.append((nr, nc))
    return result


def count_components(grid: Grid) -> int:
    """Count the number of connected regions formed by open cells."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    components = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == OPEN and not seen[r][c]:
                components += 1
                seen[r][c] = True
                stack: List[Coord] = [(r, c)]
                while stack:
                    cr, cc = stack.pop()
                    for nr, nc in open_neighbors(grid, (cr, cc)):
                        if not seen[nr][nc]:
                            seen[nr][nc] = True
                            stack.append((nr, nc))
    return components


def bfs_distances(grid: Grid, start: Coord) -> Dict[Coord, int]:
    """Return breadth-first step distances from start to every reachable open cell."""
    dist: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(grid, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def reachable_set(grid: Grid, start: Coord) -> Set[Coord]:
    """Return the set of open cells reachable from start."""
    return set(bfs_distances(grid, start).keys())


def reconstruct_path(parents: Dict[Coord, Optional[Coord]], end: Coord) -> List[Coord]:
    """Rebuild a path from start to end using a parent map."""
    path: List[Coord] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def make_result(path: List[Coord], explored: int, elapsed: float) -> Dict[str, Any]:
    """Build the standard solver result dictionary.

    ``path_length`` is the number of cells in the path (0 when no path exists).
    """
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "found_solution": bool(path_list),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": len(path_list),
        "search_time": float(elapsed),
    }


def snap_to_cell(coord: Coord) -> Coord:
    """Map an arbitrary coordinate to the even-indexed cell that contains it."""
    r, c = coord
    return r - r % 2, c - c % 2


def last_cell_index(size: int) -> int:
    """Return the largest even index strictly inside a dimension of the given size."""
    return size - 1 - ((size - 1) % 2)
