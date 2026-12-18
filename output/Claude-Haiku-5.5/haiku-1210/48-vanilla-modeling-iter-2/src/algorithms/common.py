"""Shared helpers and data structures for maze generation and solving.

Coordinate convention: every coordinate is a ``[row, column]`` pair of ints.
Maze matrices are 2-D numpy arrays of dtype uint8 where 0 is a path and 1 is a wall.
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Set, Tuple

import numpy as np

Cell = Tuple[int, int]
NEIGHBOR_OFFSETS: Tuple[Cell, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_SIZE = 3


@dataclass
class SearchResult:
    """Outcome of a single path search."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found_solution: bool = False
    error: Optional[str] = None


def validate_size(size) -> int:
    """Validate a maze size argument and return it as int."""
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"size must be an integer, got {type(size).__name__}")
    if size < MIN_MAZE_SIZE:
        raise ValueError(
            f"size must be a positive integer of at least {MIN_MAZE_SIZE}, got {size}"
        )
    return int(size)


def normalize_size(size: int) -> int:
    """Return the odd grid size used by the cell/wall lattice (rounds even up)."""
    return size if size % 2 == 1 else size + 1


def parse_point(point, name: str = "point") -> Cell:
    """Parse a [row, column] pair into a tuple of ints."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair, got {point!r}")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    return int(point[0]), int(point[1])


def check_in_bounds(point: Cell, shape, name: str = "point") -> None:
    """Raise ValueError if the point lies outside a matrix of the given shape."""
    rows, cols = shape
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for maze of shape {rows}x{cols}"
        )


def _snap_to_cell(value: int, n: int) -> int:
    """Clamp an index into the interior and move it onto an odd (cell) index."""
    low, high = 1, n - 2
    value = min(max(value, low), high)
    if value % 2 == 0:
        value = value + 1 if value + 1 <= high else value - 1
    return value


def prepare_start_point(point, size: int) -> List[int]:
    """Validate a generator start point and snap it onto a maze cell.

    Raises ValueError for out-of-bounds coordinates.
    """
    if point is None:
        point = [0, 0]
    r, c = parse_point(point, "start_point")
    check_in_bounds((r, c), (size, size), "start_point")
    return [_snap_to_cell(r, size), _snap_to_cell(c, size)]


def end_point_for(size: int) -> List[int]:
    """Return the canonical end cell (bottom-right cell) of a generated maze."""
    return [size - 2, size - 2]


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (maze ndarray, start tuple, end tuple)."""
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    maze = np.asarray(maze_matrix)
    if maze.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got shape {maze.shape}")
    if not (np.issubdtype(maze.dtype, np.integer) or np.issubdtype(maze.dtype, np.floating)):
        raise TypeError(f"maze_matrix must contain numeric values, got dtype {maze.dtype}")
    if not np.isin(maze, (0, 1)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall)")
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_in_bounds(start, maze.shape, "start_point")
    check_in_bounds(end, maze.shape, "end_point")
    if maze[start] != 0:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] != 0:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def iter_open_neighbors(maze: np.ndarray, node: Cell) -> Iterator[Cell]:
    """Yield the 4-connected neighbours of ``node`` that are paths (value 0)."""
    rows, cols = maze.shape
    r, c = node
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
            yield (nr, nc)


def reconstruct_path(parent: Dict[Cell, Cell], start: Cell, end: Cell) -> List[List[int]]:
    """Rebuild the start->end path from a parent map."""
    path = [end]
    node = end
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def build_result(found: bool, parent: Dict[Cell, Cell], start: Cell, end: Cell,
                 explored: int, elapsed: float) -> SearchResult:
    """Create a SearchResult from raw search outcome."""
    if not found:
        return SearchResult(
            path=[],
            nodes_explored=explored,
            search_time=elapsed,
            path_length=0,
            found_solution=False,
            error="no path found between start and end",
        )
    path = reconstruct_path(parent, start, end)
    return SearchResult(
        path=path,
        nodes_explored=explored,
        search_time=elapsed,
        path_length=len(path),
        found_solution=True,
        error=None,
    )


def reachable_cells(maze: np.ndarray, origin: Cell) -> Set[Cell]:
    """Return the set of open cells reachable from ``origin`` via BFS."""
    if maze[origin] != 0:
        return set()
    seen = {origin}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for nb in iter_open_neighbors(maze, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen
