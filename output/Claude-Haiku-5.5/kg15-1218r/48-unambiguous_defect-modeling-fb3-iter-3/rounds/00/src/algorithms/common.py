"""Shared constants, validation helpers and result containers.

Maze encoding: ``0`` marks an open path cell and ``1`` marks a wall.
All coordinates use the ``[row, column]`` convention.
"""

from collections import deque
from dataclasses import dataclass
from typing import Any, List, Set, Tuple

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

Coordinate = Tuple[int, int]


@dataclass
class GenerationResult:
    """Result returned by the maze generator algorithms."""

    maze_matrix: np.ndarray
    generation_time: float
    start_point: List[int]
    end_point: List[int]


@dataclass
class SearchResult:
    """Result returned by the pathfinding algorithms."""

    path_coordinates: List[List[int]]
    nodes_explored: int
    search_time: float
    path_length: int
    found_solution: bool


def validate_size(size: Any) -> int:
    """Validate the number of cells per side of a maze."""
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise ValueError(f"size must be an integer, got {type(size).__name__}")
    if size < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    return int(size)


def normalize_point(point: Any, name: str = "point") -> Coordinate:
    """Convert a coordinate-like value into a ``(row, column)`` tuple of ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        arr = np.asarray(point)
    except Exception as exc:  # pragma: no cover - defensive
        raise ValueError(f"{name} cannot be converted to an array: {exc}") from exc
    if arr.shape != (2,):
        raise ValueError(
            f"{name} must contain exactly two values [row, column], got shape {arr.shape}"
        )
    if np.issubdtype(arr.dtype, np.integer):
        pass
    elif np.issubdtype(arr.dtype, np.floating) and np.all(np.mod(arr, 1) == 0):
        arr = arr.astype(np.int64)
    else:
        raise ValueError(f"{name} must contain integers, got dtype {arr.dtype}")
    return int(arr[0]), int(arr[1])


def coerce_maze_matrix(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return it as a 2-D uint8 array of 0/1 values."""
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if not (np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.bool_)):
        raise ValueError(f"maze matrix must be numeric (0 = path, 1 = wall), got dtype {arr.dtype}")
    if not np.all((arr == PATH_VALUE) | (arr == WALL_VALUE)):
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def in_bounds(shape: Tuple[int, int], row: int, col: int) -> bool:
    """Return True if ``(row, col)`` lies inside a matrix of the given shape."""
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any):
    """Validate maze and endpoints for a search.

    Returns ``(maze, start, end)`` where maze is a uint8 array and start/end are tuples.
    Raises ValueError with a descriptive message on invalid input.
    """
    maze = coerce_maze_matrix(maze_matrix)
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(maze.shape, point[0], point[1]):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze of shape {maze.shape}"
            )
        if maze[point[0], point[1]] != PATH_VALUE:
            raise ValueError(f"{name} {list(point)} is a wall cell")
    return maze, start, end


def flood_fill(maze: np.ndarray, start: Coordinate) -> Set[Coordinate]:
    """Return every open cell reachable from ``start`` (4-connectivity)."""
    grid = maze.tolist()
    rows, cols = maze.shape
    seen: Set[Coordinate] = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if in_bounds((rows, cols), nr, nc) and grid[nr][nc] == PATH_VALUE:
                nb = (nr, nc)
                if nb not in seen:
                    seen.add(nb)
                    queue.append(nb)
    return seen


def count_open_regions(maze: np.ndarray) -> int:
    """Count the number of disconnected groups of open cells."""
    rows, cols = maze.shape
    visited = np.zeros((rows, cols), dtype=bool)
    regions = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH_VALUE and not visited[r, c]:
                regions += 1
                for pr, pc in flood_fill(maze, (r, c)):
                    visited[pr, pc] = True
    return regions


def reconstruct_path(parents: dict, end: Coordinate) -> List[List[int]]:
    """Rebuild a start-to-end coordinate list from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def make_search_result(parents: dict, end: Coordinate, found: bool,
                       explored: int, elapsed: float) -> SearchResult:
    """Build a SearchResult from raw search outcomes."""
    path = reconstruct_path(parents, end) if found else []
    return SearchResult(
        path_coordinates=path,
        nodes_explored=int(explored),
        search_time=float(elapsed),
        path_length=max(len(path) - 1, 0),
        found_solution=bool(found),
    )


def start_cell_from_point(start_point: Any, cells: int) -> Coordinate:
    """Map a matrix coordinate of the start point to a maze cell index.

    The matrix side is ``2*cells+1``; cell ``(i, j)`` lives at matrix ``(2i+1, 2j+1)``.
    """
    row, col = normalize_point(start_point, "start_point")
    side = 2 * cells + 1
    if not in_bounds((side, side), row, col):
        raise ValueError(
            f"start_point {[row, col]} is out of bounds for maze of shape ({side}, {side})"
        )
    cell_r = min(max((row - 1) // 2, 0), cells - 1)
    cell_c = min(max((col - 1) // 2, 0), cells - 1)
    return cell_r, cell_c


def default_endpoints(cells: int, start: List[int]) -> Tuple[List[int], List[int]]:
    """Return matrix start and end coordinates for a generated maze."""
    end = [2 * cells - 1, 2 * cells - 1]
    if end == start:
        end = [1, 1]
    return start, end
