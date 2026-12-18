"""Shared data structures and helper functions for maze algorithms.

Coordinate convention: every coordinate is a (row, column) pair, expressed
as a tuple internally and as a [row, column] list in public results.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

Coord = Tuple[int, int]
DIRECTIONS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run.

    path_length is the number of moves (steps) on the path.
    """

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
    error: Optional[str] = None


def validate_maze_array(maze_matrix: Any) -> Optional[str]:
    """Return an error description if the matrix is not a usable maze, else None."""
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
    if not (np.issubdtype(maze_matrix.dtype, np.integer)
            or np.issubdtype(maze_matrix.dtype, np.floating)):
        return f"maze_matrix must have a numeric dtype, got {maze_matrix.dtype}"
    if not np.all((maze_matrix == 0) | (maze_matrix == 1)):
        return "maze_matrix may only contain the values 0 (path) and 1 (wall)"
    return None


def parse_coordinate(coord: Any, shape: Sequence[int],
                     name: str = "coordinate") -> Tuple[Optional[Coord], Optional[str]]:
    """Parse and bounds-check a [row, column] coordinate."""
    if coord is None:
        return None, f"{name} is missing"
    if isinstance(coord, (str, bytes, dict)):
        return None, f"{name} must be a [row, column] pair, got {coord!r}"
    try:
        length = len(coord)
    except TypeError:
        return None, f"{name} must be a [row, column] pair, got {coord!r}"
    if length != 2:
        return None, f"{name} must have exactly 2 elements, got {length}"
    values: List[int] = []
    for value in coord:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            return None, f"{name} must contain integers, got {coord!r}"
        values.append(int(value))
    row, col = values
    rows, cols = int(shape[0]), int(shape[1])
    if not (0 <= row < rows and 0 <= col < cols):
        return None, (f"{name} [{row}, {col}] is out of bounds for maze shape "
                      f"({rows}, {cols})")
    return (row, col), None


def prepare_search(maze_matrix: Any, start_point: Any,
                   end_point: Any) -> Tuple[Optional[Coord], Optional[Coord], Optional[str]]:
    """Validate a maze and its start/end points before searching."""
    error = validate_maze_array(maze_matrix)
    if error is not None:
        return None, None, error
    start, error = parse_coordinate(start_point, maze_matrix.shape, "start_point")
    if error is not None:
        return None, None, error
    end, error = parse_coordinate(end_point, maze_matrix.shape, "end_point")
    if error is not None:
        return None, None, error
    if maze_matrix[start] != 0:
        return None, None, f"start_point {list(start)} is a wall"
    if maze_matrix[end] != 0:
        return None, None, f"end_point {list(end)} is a wall"
    return start, end, None


def iter_neighbors(node: Coord, rows: int, cols: int) -> Sequence[Coord]:
    """Return in-bounds 4-connected neighbours of a node."""
    row, col = node
    result: List[Coord] = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parents: Dict[Coord, Optional[Coord]], end: Coord) -> List[Coord]:
    """Walk parent links back from end to start and return the forward path."""
    path: List[Coord] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def path_to_list(path: Sequence[Coord]) -> List[List[int]]:
    """Convert a list of coordinate tuples to a list of [row, column] lists."""
    return [[int(row), int(col)] for row, col in path]


def count_components(open_mask: Any) -> int:
    """Count 4-connected regions of open (True) cells."""
    grid = np.asarray(open_mask, dtype=bool).tolist()
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                count += 1
                seen[r][c] = True
                queue = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for n_row, n_col in iter_neighbors(node, rows, cols):
                        if grid[n_row][n_col] and not seen[n_row][n_col]:
                            seen[n_row][n_col] = True
                            queue.append((n_row, n_col))
    return count


def bfs_distances(open_mask: Any, start: Coord) -> Dict[Coord, int]:
    """Return the BFS step distance from start to every reachable open cell."""
    grid = np.asarray(open_mask, dtype=bool).tolist()
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    start = (int(start[0]), int(start[1]))
    distances: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for n_row, n_col in iter_neighbors(node, rows, cols):
            if grid[n_row][n_col] and (n_row, n_col) not in distances:
                distances[(n_row, n_col)] = distances[node] + 1
                queue.append((n_row, n_col))
    return distances
