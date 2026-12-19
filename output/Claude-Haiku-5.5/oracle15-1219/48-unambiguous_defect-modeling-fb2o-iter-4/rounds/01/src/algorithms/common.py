"""Shared helpers for maze generation and search algorithms.

Conventions used across the project:
    * A maze is a 2-D numpy array. 0 denotes an open path cell and 1 a wall.
    * Coordinates are [row, column] pairs.
    * A search path is a list of [row, column] lists, from start to end.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Result of a pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0

    @property
    def found(self) -> bool:
        """True when a path from start to end was found."""
        return len(self.path) > 0

    def to_dict(self) -> dict:
        """Convert the result to a plain dictionary."""
        return {
            "found_solution": self.found,
            "path": [list(node) for node in self.path],
            "explored_nodes_count": int(self.nodes_explored),
            "path_length": int(self.path_length),
            "search_time": float(self.search_time),
        }


def check_maze_matrix(maze_matrix) -> np.ndarray:
    """Convert input to a 2-D numeric numpy array or raise ValueError."""
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(maze_matrix, (str, bytes)):
        raise ValueError("maze matrix must be numeric, not a string")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy raises several exception types
        raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    if arr.dtype == object:
        raise ValueError("maze matrix contains non-numeric values")
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be two-dimensional, got {arr.ndim} dimension(s)")
    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        raise ValueError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    return arr


def parse_coordinate(value, name: str, shape: Sequence[int]) -> Tuple[int, int]:
    """Validate a [row, column] coordinate against a matrix shape."""
    if value is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {value!r}")
    row, col = value
    for item in (row, col):
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
    row, col = int(row), int(col)
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze shape {tuple(shape)}"
        )
    return row, col


def open_grid(maze_matrix) -> List[List[bool]]:
    """Return nested lists where True marks an open (0-valued) cell."""
    arr = np.asarray(maze_matrix)
    return (arr == 0).tolist()


def grid_neighbors(grid: List[List[bool]], node: Tuple[int, int]) -> List[Tuple[int, int]]:
    """Return the open 4-neighbours of a node."""
    row, col = node
    rows = len(grid)
    cols = len(grid[0])
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
            result.append((nr, nc))
    return result


def bfs_distances(grid: List[List[bool]], source: Tuple[int, int]) -> Dict[Tuple[int, int], int]:
    """Breadth-first distances (in steps) from source to all reachable open cells."""
    dist = {source: 0}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        for nb in grid_neighbors(grid, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_components(grid: List[List[bool]]) -> int:
    """Count connected regions formed by open cells."""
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
                    for nr, nc in grid_neighbors(grid, node):
                        if not seen[nr][nc]:
                            seen[nr][nc] = True
                            queue.append((nr, nc))
    return count


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (grid, start, end)."""
    arr = check_maze_matrix(maze_matrix)
    start = parse_coordinate(start_point, "start_point", arr.shape)
    end = parse_coordinate(end_point, "end_point", arr.shape)
    grid = open_grid(arr)
    if not grid[start[0]][start[1]]:
        raise ValueError(f"start point {list(start)} is a wall")
    if not grid[end[0]][end[1]]:
        raise ValueError(f"end point {list(end)} is a wall")
    return grid, start, end


def reconstruct_path(parent: Dict[Tuple[int, int], Optional[Tuple[int, int]]],
                     end: Tuple[int, int]) -> List[List[int]]:
    """Rebuild a start-to-end path from a parent map."""
    path = []
    node: Optional[Tuple[int, int]] = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def normalize_size(size) -> Tuple[int, int]:
    """Convert an int or (rows, cols) size into a validated (rows, cols) tuple."""
    if isinstance(size, bool):
        raise ValueError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif (isinstance(size, (list, tuple)) and len(size) == 2
          and all(isinstance(x, (int, np.integer)) and not isinstance(x, bool) for x in size)):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError(f"size must be an integer or a (rows, cols) pair, got {size!r}")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {size!r}")
    if rows < 3 or cols < 3:
        raise ValueError("maze size must be at least 3 in each dimension")
    return rows, cols


def last_cell_index(n: int) -> int:
    """Largest odd index that can hold a maze cell in a dimension of length n."""
    idx = n - 2
    if idx % 2 == 0:
        idx -= 1
    return idx


def snap_to_cell(value: int, n: int) -> int:
    """Move a coordinate onto the nearest odd (cell) index inside the maze."""
    v = value if value % 2 == 1 else value - 1
    return max(1, min(v, last_cell_index(n)))
