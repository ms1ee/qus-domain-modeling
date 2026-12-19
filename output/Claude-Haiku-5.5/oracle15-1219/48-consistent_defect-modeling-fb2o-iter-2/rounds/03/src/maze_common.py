"""Shared helpers for maze generation, solving, validation and analysis.

Conventions:
    * Maze matrices are 2-D numpy arrays where 1 is a passable path cell and
      0 is a wall.
    * Coordinates use the [row, column] format everywhere.
    * Paths are lists of [row, column] coordinates ordered from start to end.
"""

import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
PATH_VALUE = 1
WALL_VALUE = 0


@dataclass
class SearchResult:
    """Result produced by a single pathfinding run."""

    path: list = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
    error: str = ""


def normalize_coordinate(point, name="point"):
    """Convert a coordinate into a list ``[row, column]`` of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    coords = []
    for value in point:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return coords


def validate_size(size, minimum=1):
    """Validate a maze size given as (rows, columns) and return two ints."""
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if not isinstance(size, (list, tuple)) or len(size) != 2:
        raise ValueError(f"size must be a (rows, columns) pair, got {size!r}")
    dims = []
    for value in size:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"size values must be integers, got {value!r}")
        if value < minimum:
            raise ValueError(
                f"invalid maze size {tuple(size)}: each dimension must be >= {minimum}"
            )
        dims.append(int(value))
    return dims[0], dims[1]


def validate_in_bounds(point, shape, name="point"):
    """Raise ValueError if point lies outside a maze of the given shape."""
    height, width = shape
    if not (0 <= point[0] < height and 0 <= point[1] < width):
        raise ValueError(f"{name} {point} is out of bounds for maze of shape {shape}")


def validate_maze_array(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises TypeError for non-numeric content and ValueError for empty,
    non-2D or out-of-range (non 0/1) matrices.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.dtype.kind not in ("b", "i", "u", "f"):
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix may only contain 0 (wall) and 1 (path)")
    return arr.astype(np.uint8)


def check_point_on_grid(arr, point, name="point"):
    """Ensure a point is inside the maze and on a passable cell."""
    validate_in_bounds(point, arr.shape, name)
    if arr[point[0], point[1]] != PATH_VALUE:
        raise ValueError(f"{name} {point} is on a wall")


def prepare_search(maze_matrix, start_point, end_point):
    """Validate inputs for a search and return (grid, start, end).

    ``grid`` is a list of lists of ints, ``start`` and ``end`` are lists.
    """
    arr = validate_maze_array(maze_matrix)
    start = normalize_coordinate(start_point, "start_point")
    end = normalize_coordinate(end_point, "end_point")
    check_point_on_grid(arr, start, "start_point")
    check_point_on_grid(arr, end, "end_point")
    return arr.tolist(), start, end


def open_neighbors(grid, cell):
    """Return the passable 4-neighbours of a cell as tuples."""
    r, c = cell
    height = len(grid)
    width = len(grid[0])
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < height and 0 <= nc < width and grid[nr][nc] == PATH_VALUE:
            result.append((nr, nc))
    return result


def reconstruct_path(parent, end):
    """Backtrack parent links from end to start; returns [[r, c], ...] start -> end."""
    path = []
    cur = end
    while cur is not None:
        path.append([cur[0], cur[1]])
        cur = parent[cur]
    path.reverse()
    return path


def is_reachable(grid, start, end):
    """Return True if end can be reached from start through passable cells."""
    start = tuple(start)
    end = tuple(end)
    seen = {start}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        if cur == end:
            return True
        for nb in open_neighbors(grid, cur):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False


def farthest_cell(maze, start):
    """Return the cell farthest (in steps) from start, as [row, column]."""
    grid = np.asarray(maze).tolist()
    start = tuple(start)
    dist = {start: 0}
    queue = deque([start])
    far = start
    while queue:
        cur = queue.popleft()
        if dist[cur] > dist[far]:
            far = cur
        for nb in open_neighbors(grid, cur):
            if nb not in dist:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return [far[0], far[1]]


def count_open_components(arr):
    """Count connected components of passable (1) cells."""
    grid = np.asarray(arr).tolist()
    height = len(grid)
    width = len(grid[0]) if height else 0
    seen = set()
    count = 0
    for r in range(height):
        for c in range(width):
            if grid[r][c] == PATH_VALUE and (r, c) not in seen:
                count += 1
                seen.add((r, c))
                queue = deque([(r, c)])
                while queue:
                    cur = queue.popleft()
                    for nb in open_neighbors(grid, cur):
                        if nb not in seen:
                            seen.add(nb)
                            queue.append(nb)
    return count


def node_count(length, offset):
    """Number of cell nodes along one axis; nodes sit at offset + 2k."""
    return max(0, (length - offset + 1) // 2)


def snap_to_node(position, count, offset):
    """Snap a pixel coordinate to the nearest node coordinate on one axis."""
    if count <= 0:
        raise ValueError("maze is too small to contain any cells")
    k = (position - offset) // 2
    k = min(max(k, 0), count - 1)
    return offset + 2 * k


class BaseSolver:
    """Template for pathfinding solvers; subclasses implement ``_search``."""

    name = "base"

    def solve(self, maze_matrix, start_point, end_point):
        """Run the search and return a SearchResult (never raises for bad input)."""
        try:
            grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return SearchResult(error=str(exc))
        began = time.perf_counter()
        path, explored = self._search(grid, tuple(start), tuple(end))
        elapsed = time.perf_counter() - began
        found = bool(path)
        return SearchResult(
            path=path,
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(path),
            found=found,
            error="" if found else "no path exists between start and end",
        )

    def _search(self, grid, start, end):
        """Return (path from start to end, nodes explored)."""
        raise NotImplementedError
