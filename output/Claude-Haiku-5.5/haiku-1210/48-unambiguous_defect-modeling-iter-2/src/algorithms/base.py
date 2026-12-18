"""Shared constants, helpers and result containers for maze algorithms.

Maze convention: a 2-D matrix where 0 is an open passage and 1 is a wall.
All coordinates are [row, column].
"""

import time  # noqa: F401  (kept for subclasses that import time helpers from here)
from collections import deque
from dataclasses import dataclass, field

import numpy as np

OPEN = 0
WALL = 1
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class PathResult:
    """Outcome of a single search run."""

    path: list = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False

    def to_dict(self) -> dict:
        return {
            "found_solution": bool(self.found),
            "path": self.path,
            "explored_nodes_count": int(self.nodes_explored),
            "path_length": int(self.path_length),
            "search_time": float(self.search_time),
        }


def normalize_size(size) -> tuple:
    """Turn an int or (rows, cols) into odd matrix dimensions (minimum 3).

    Maze cells live on odd indices, so even dimensions are increased by one.
    Raises TypeError for non-integers and ValueError for non-positive sizes.
    """
    if isinstance(size, (tuple, list, np.ndarray)):
        if len(size) != 2:
            raise ValueError("size must contain exactly two dimensions (rows, cols)")
        rows, cols = size[0], size[1]
    else:
        rows = cols = size
    dims = []
    for name, value in (("rows", rows), ("cols", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"maze {name} must be an integer, got {type(value).__name__}")
        if value < 1:
            raise ValueError(f"maze {name} must be positive, got {value}")
        value = int(value)
        if value % 2 == 0:
            value += 1
        dims.append(max(value, 3))
    return dims[0], dims[1]


def normalize_point(point, shape) -> tuple:
    """Validate a [row, col] point against a matrix shape and return a tuple of ints."""
    if point is None:
        raise ValueError("point must not be None")
    try:
        seq = list(point)
    except TypeError:
        raise ValueError("point must be a sequence [row, col]")
    if len(seq) != 2:
        raise ValueError(f"point must have exactly two coordinates, got {len(seq)}")
    for value in seq:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"point coordinates must be integers, got {value!r}")
    r, c = int(seq[0]), int(seq[1])
    if not (0 <= r < shape[0] and 0 <= c < shape[1]):
        raise ValueError(f"point [{r}, {c}] is out of bounds for maze of shape {tuple(shape)}")
    return r, c


def snap_to_cell(shape, point) -> tuple:
    """Snap a matrix coordinate to the nearest passage-cell coordinate (odd indices)."""
    rows, cols = shape
    cell_rows = (rows - 1) // 2
    cell_cols = (cols - 1) // 2
    r, c = point
    ci = min(max(int(np.floor((r - 1) / 2 + 0.5)), 0), cell_rows - 1)
    cj = min(max(int(np.floor((c - 1) / 2 + 0.5)), 0), cell_cols - 1)
    return 2 * ci + 1, 2 * cj + 1


def open_neighbors(maze, r, c):
    """Yield 4-connected open neighbours of (r, c) as tuples."""
    rows, cols = maze.shape
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == OPEN:
            yield (nr, nc)


def reconstruct_path(parents, end) -> list:
    """Rebuild a [row, col] list from a parent map ending at ``end``."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def bfs_distances(maze, start) -> dict:
    """Breadth-first distances (in steps) from start to every reachable open cell."""
    start = (int(start[0]), int(start[1]))
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(maze, node[0], node[1]):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_components(maze) -> int:
    """Count 4-connected components of open cells."""
    seen = np.zeros(maze.shape, dtype=bool)
    count = 0
    for r, c in np.argwhere(maze == OPEN):
        r, c = int(r), int(c)
        if seen[r, c]:
            continue
        count += 1
        seen[r, c] = True
        queue = deque([(r, c)])
        while queue:
            node = queue.popleft()
            for nb in open_neighbors(maze, node[0], node[1]):
                if not seen[nb]:
                    seen[nb] = True
                    queue.append(nb)
    return count


def is_valid_path(maze, path, start, end) -> bool:
    """Check that path starts at start, ends at end, uses open cells and unit steps."""
    if not path:
        return False
    if [int(path[0][0]), int(path[0][1])] != [int(start[0]), int(start[1])]:
        return False
    if [int(path[-1][0]), int(path[-1][1])] != [int(end[0]), int(end[1])]:
        return False
    for node in path:
        r, c = int(node[0]), int(node[1])
        if not (0 <= r < maze.shape[0] and 0 <= c < maze.shape[1]) or maze[r, c] != OPEN:
            return False
    for a, b in zip(path, path[1:]):
        if abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1])) != 1:
            return False
    return True


class PathSolver:
    """Base class for pathfinding algorithms."""

    algorithm_name = "base"

    def __init__(self):
        self.visit_status = None

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        raise NotImplementedError

    @staticmethod
    def _as_tuple(point) -> tuple:
        return int(point[0]), int(point[1])
