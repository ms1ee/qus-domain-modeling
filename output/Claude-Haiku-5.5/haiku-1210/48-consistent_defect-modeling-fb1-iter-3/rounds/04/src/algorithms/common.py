"""Shared helpers for maze generation, solving and analysis.

Conventions:
- Coordinates are [row, column] pairs.
- In maze matrices 0 marks a passable path cell and 1 marks a wall.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np

Point = Tuple[int, int]
MOVES: Tuple[Point, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
PATH_VALUE = 0
WALL_VALUE = 1


@dataclass
class SearchResult:
    """Result of a single pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found_solution: bool = False
    error: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to the dictionary format returned by PathFinder."""
        return {
            "found_solution": self.found_solution,
            "path": self.path,
            "explored_nodes_count": self.nodes_explored,
            "path_length": self.path_length,
            "search_time": self.search_time,
            "error": self.error,
        }


def parse_point(point, name: str = "point") -> Point:
    """Normalize a [row, column] coordinate to a tuple of ints."""
    if point is None:
        raise ValueError(f"{name} must be provided as [row, column]")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    return int(row), int(col)


def check_maze_array(maze_matrix) -> Optional[str]:
    """Return an error message if maze_matrix is not a usable integer 2-D array."""
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
    if not (
        np.issubdtype(maze_matrix.dtype, np.integer)
        or np.issubdtype(maze_matrix.dtype, np.bool_)
    ):
        return f"maze_matrix must have an integer dtype, got {maze_matrix.dtype}"
    return None


def validate_maze_values(maze_matrix: np.ndarray) -> Optional[str]:
    """Return an error message if the matrix contains values other than 0 and 1."""
    if not np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE)).all():
        return "maze_matrix may only contain 0 (path) and 1 (wall) values"
    return None


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns (start, end, error). error is None when inputs are valid.
    """
    error = check_maze_array(maze_matrix) or validate_maze_values(maze_matrix)
    if error is not None:
        return None, None, error
    try:
        start = parse_point(start_point, "start_point")
        end = parse_point(end_point, "end_point")
    except ValueError as exc:
        return None, None, str(exc)
    rows, cols = maze_matrix.shape
    for name, point in (("start_point", start), ("end_point", end)):
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            return None, None, (
                f"{name} {list(point)} is out of bounds for maze shape {(rows, cols)}"
            )
        if maze_matrix[point] != PATH_VALUE:
            return None, None, f"{name} {list(point)} is a wall cell"
    return start, end, None


def open_neighbors(maze: np.ndarray, node: Point) -> Iterator[Point]:
    """Yield in-bounds passable neighbours of a node (4-connectivity)."""
    rows, cols = maze.shape
    row, col = node
    for d_row, d_col in MOVES:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH_VALUE:
            yield (n_row, n_col)


def reconstruct_path(parents: Dict[Point, Optional[Point]], end: Point) -> List[List[int]]:
    """Build the path from end back to start using a parent map."""
    path: List[List[int]] = []
    current: Optional[Point] = end
    while current is not None:
        path.append([current[0], current[1]])
        current = parents[current]
    return path


def make_result(path: List[List[int]], explored: int, elapsed: float) -> SearchResult:
    """Create a successful SearchResult."""
    return SearchResult(
        path=path,
        nodes_explored=explored,
        search_time=elapsed,
        path_length=len(path),
        found_solution=bool(path),
        error=None,
    )


def grid_distances(maze: np.ndarray, source: Point) -> Dict[Point, int]:
    """Breadth-first distances from source to every reachable open cell.

    The dictionary preserves BFS discovery order.
    """
    dist: Dict[Point, int] = {source: 0}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(maze, node):
            if neighbour not in dist:
                dist[neighbour] = dist[node] + 1
                queue.append(neighbour)
    return dist


def farthest_node(dist: Dict[Point, int]) -> Point:
    """Return the node with the largest distance (last discovered on ties)."""
    best: Optional[Point] = None
    for node, value in dist.items():
        if best is None or value >= dist[best]:
            best = node
    assert best is not None
    return best


def lattice_count(size: int, origin: int) -> int:
    """Number of lattice cells along one axis whose index is origin + 2k <= size - 1."""
    return (size - 1 - origin) // 2 + 1


def cell_to_matrix(cell: Point, origin: Point) -> Point:
    """Convert lattice cell index to matrix coordinates given (row, col) origin."""
    origin_row, origin_col = origin
    return origin_row + 2 * cell[0], origin_col + 2 * cell[1]


def build_matrix(
    size: int,
    origin: Point,
    cell_rows: int,
    cell_cols: int,
    edges: List[Tuple[Point, Point]],
    dtype,
) -> np.ndarray:
    """Create a size x size maze matrix from a lattice of cells and open edges.

    Cell (i, j) lives at matrix position (origin_row + 2i, origin_col + 2j).
    Each open edge between two neighbouring cells opens the midpoint.
    """
    origin_row, origin_col = origin
    matrix = np.ones((size, size), dtype=dtype)
    for i in range(cell_rows):
        for j in range(cell_cols):
            matrix[origin_row + 2 * i, origin_col + 2 * j] = PATH_VALUE
    for cell_a, cell_b in edges:
        a_row, a_col = cell_to_matrix(cell_a, origin)
        b_row, b_col = cell_to_matrix(cell_b, origin)
        matrix[(a_row + b_row) // 2, (a_col + b_col) // 2] = PATH_VALUE
    return matrix


def cell_index_of(value: int, origin: int, count: int) -> int:
    """Snap a matrix coordinate on one axis to the nearest lattice cell index."""
    return min(count - 1, max(0, (value - origin) // 2))


def validate_size(size) -> int:
    """Validate a maze size argument (integer >= 3)."""
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise ValueError(f"size must be an integer, got {type(size).__name__}")
    size = int(size)
    if size < 3:
        raise ValueError(f"size must be at least 3, got {size}")
    return size


def validate_generation_start(point, size: int) -> Point:
    """Validate a generator start point against the maze size."""
    start = parse_point(point, "start_point")
    if not (0 <= start[0] < size and 0 <= start[1] < size):
        raise ValueError(f"start_point {list(start)} is out of bounds for size {size}")
    return start
