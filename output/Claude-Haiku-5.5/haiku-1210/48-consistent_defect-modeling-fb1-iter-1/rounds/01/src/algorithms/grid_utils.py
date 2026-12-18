"""Shared helpers for maze grids, coordinates and search results.

Conventions used across the project:
- A maze matrix is a 2-D numpy array where 0 marks an open path cell and
  1 marks a wall.
- Coordinates are [row, column] pairs.
- Solution paths are lists of coordinates ordered from the end point back to
  the start point (the data-format convention of the PRD).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1

Coord = Tuple[int, int]

# Neighbour order: up, down, left, right.
NEIGHBOR_OFFSETS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run."""

    found_solution: bool
    path: List[List[int]]
    explored_nodes_count: int
    path_length: int
    search_time: float
    visited_order: List[List[int]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "found_solution": bool(self.found_solution),
            "path": [list(p) for p in self.path],
            "explored_nodes_count": int(self.explored_nodes_count),
            "path_length": int(self.path_length),
            "search_time": float(self.search_time),
            "visited_order": [list(p) for p in self.visited_order],
        }


def as_int(value, name: str) -> int:
    """Return value as a Python int, rejecting bools and non-integers."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def normalize_size(size) -> Tuple[int, int]:
    """Convert an int or (rows, columns) pair into a validated shape tuple."""
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError("size must be an integer or a (rows, columns) pair")
        rows = as_int(size[0], "size rows")
        cols = as_int(size[1], "size columns")
    else:
        rows = cols = as_int(size, "size")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    return rows, cols


def normalize_point(point, name: str = "point") -> Coord:
    """Convert a [row, column] pair into a tuple of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if not isinstance(point, (list, tuple, np.ndarray)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair")
    return as_int(point[0], f"{name} row"), as_int(point[1], f"{name} column")


def is_in_bounds(point: Coord, shape: Sequence[int]) -> bool:
    row, col = point
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def validate_maze_matrix(maze_matrix) -> np.ndarray:
    """Return the maze as a 2-D integer array of 0/1 values or raise an error."""
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except (ValueError, TypeError) as exc:
            raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.dtype.kind not in ("b", "i", "u"):
        raise TypeError(
            f"maze matrix must contain integer values (0 or 1), got dtype {arr.dtype}"
        )
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be two-dimensional, got shape {arr.shape}")
    if np.any((arr != 0) & (arr != 1)):
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return arr


def check_endpoints(maze: np.ndarray, start: Coord, end: Coord) -> None:
    """Raise ValueError if start or end is outside the maze or on a wall."""
    for name, point in (("start_point", start), ("end_point", end)):
        if not is_in_bounds(point, maze.shape):
            raise ValueError(
                f"{name} {list(point)} is outside the maze of shape {maze.shape}"
            )
        if maze[point[0], point[1]] != PATH_VALUE:
            raise ValueError(f"{name} {list(point)} is a wall, not a path cell")


def open_neighbors(maze: np.ndarray, point: Coord) -> List[Coord]:
    """Return the open (0-valued) orthogonal neighbours of a cell."""
    row, col = point
    rows, cols = maze.shape
    result: List[Coord] = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH_VALUE:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parents: Dict[Coord, Optional[Coord]], goal: Coord) -> List[Coord]:
    """Walk parent links from goal back to the root; returns goal ... root."""
    path: List[Coord] = []
    node: Optional[Coord] = goal
    while node is not None:
        path.append(node)
        node = parents[node]
    return path


def to_coord_list(points: Iterable[Coord]) -> List[List[int]]:
    return [[int(p[0]), int(p[1])] for p in points]


def build_search_result(
    found: bool,
    parents: Dict[Coord, Optional[Coord]],
    end: Coord,
    visit_order: List[Coord],
    elapsed: float,
) -> SearchResult:
    path = reconstruct_path(parents, end) if found else []
    path_length = len(path) - 1 if found else 0
    return SearchResult(
        found_solution=found,
        path=to_coord_list(path),
        explored_nodes_count=len(visit_order),
        path_length=path_length,
        search_time=float(elapsed),
        visited_order=to_coord_list(visit_order),
    )


def bfs_distances(maze: np.ndarray, start: Coord) -> Dict[Coord, int]:
    """Breadth-first distances (in steps) from start to every reachable open cell.

    Dictionary insertion order follows BFS discovery order.
    """
    dist: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(maze, node):
            if neighbour not in dist:
                dist[neighbour] = dist[node] + 1
                queue.append(neighbour)
    return dist


def farthest_point(maze: np.ndarray, start: Coord) -> Coord:
    """Return the open cell farthest (in steps) from start."""
    dist = bfs_distances(maze, start)
    best = start
    for node, value in dist.items():
        if value >= dist[best]:
            best = node
    return best


def count_components(maze: np.ndarray) -> int:
    """Count connected components formed by open cells."""
    rows, cols = maze.shape
    seen = np.zeros(maze.shape, dtype=bool)
    count = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == PATH_VALUE and not seen[row, col]:
                count += 1
                seen[row, col] = True
                stack: List[Coord] = [(row, col)]
                while stack:
                    node = stack.pop()
                    for neighbour in open_neighbors(maze, node):
                        if not seen[neighbour[0], neighbour[1]]:
                            seen[neighbour[0], neighbour[1]] = True
                            stack.append(neighbour)
    return count


# ---------------------------------------------------------------------------
# Cell-grid helpers used by the maze generators.
# Logical cells live on every second row/column, anchored at the start point,
# so the start point is always a logical cell.
# ---------------------------------------------------------------------------

def cell_anchor(start: Coord) -> Coord:
    return start[0] % 2, start[1] % 2


def cell_grid_dims(shape: Sequence[int], anchor: Coord) -> Coord:
    rows, cols = shape
    return (
        len(range(anchor[0], rows, 2)),
        len(range(anchor[1], cols, 2)),
    )


def cell_to_matrix(cell: Coord, anchor: Coord) -> Coord:
    return anchor[0] + 2 * cell[0], anchor[1] + 2 * cell[1]
