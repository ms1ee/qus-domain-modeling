"""Shared helpers for maze generators, solvers and validators.

Conventions:
    * Maze matrices are 2-D numpy arrays. 0 marks a passage, 1 marks a wall.
    * Coordinates are [row, column] pairs (tuples internally).
"""

from collections import deque
from typing import Dict, List, Sequence, Tuple

import numpy as np

PASSAGE = 0
WALL = 1
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_SIZE = 3

Coordinate = Tuple[int, int]


def _is_integer(value) -> bool:
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def parse_size(size) -> Coordinate:
    """Return (rows, cols) for an int or a (rows, cols) pair."""
    if _is_integer(size):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        if not all(_is_integer(v) for v in size):
            raise TypeError(f"size values must be integers, got {list(size)!r}")
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a (rows, columns) pair")
    if rows < 0 or cols < 0:
        raise ValueError(f"maze size must not be negative, got {rows}x{cols}")
    if rows < MIN_SIZE or cols < MIN_SIZE:
        raise ValueError(f"maze size must be at least {MIN_SIZE}x{MIN_SIZE}, got {rows}x{cols}")
    return rows, cols


def parse_point(point, name: str = "point") -> Coordinate:
    """Convert a [row, column] pair to a tuple of ints."""
    if point is None or isinstance(point, (str, bytes, dict, set)):
        raise TypeError(f"{name} must be a [row, column] pair, got {point!r}")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] pair, got {point!r}") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly 2 values [row, column], got {len(values)}")
    if not all(_is_integer(v) for v in values):
        raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    return int(values[0]), int(values[1])


def check_in_bounds(coord: Coordinate, rows: int, cols: int, name: str = "point") -> None:
    """Raise ValueError if coord lies outside a rows x cols matrix."""
    r, c = coord
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"{name} {list(coord)} is out of bounds for a {rows}x{cols} maze")


def prepare_maze(maze_matrix) -> np.ndarray:
    """Validate a maze matrix and return a uint8 copy with values 0/1."""
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values, got dtype '{arr.dtype}'")
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    valid = np.isin(arr, (0, 1))
    if not valid.all():
        bad = np.unique(arr[~valid])[:5].tolist()
        raise ValueError(f"maze matrix values must be 0 (passage) or 1 (wall); found {bad}")
    return arr.astype(np.uint8)


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze, start and end; return (maze, start, end)."""
    maze = prepare_maze(maze_matrix)
    rows, cols = maze.shape
    start = parse_point(start_point, "start_point")
    check_in_bounds(start, rows, cols, "start_point")
    end = parse_point(end_point, "end_point")
    check_in_bounds(end, rows, cols, "end_point")
    if maze[start] != PASSAGE:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] != PASSAGE:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def passable_neighbors(grid: List[List[int]], rows: int, cols: int, node: Coordinate) -> List[Coordinate]:
    """Return the passable 4-neighbours of node (grid is a nested list)."""
    r, c = node
    result = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] == PASSAGE:
            result.append((nr, nc))
    return result


def reconstruct_path(parent: Dict[Coordinate, object], end: Coordinate) -> List[Coordinate]:
    """Rebuild the path from start to end using parent pointers."""
    path: List[Coordinate] = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def to_coordinate_list(path: Sequence[Coordinate]) -> List[List[int]]:
    """Convert tuple coordinates to [row, column] lists."""
    return [[int(r), int(c)] for r, c in path]


def build_search_result(algorithm: str, found: bool, path: Sequence[Coordinate],
                        explored: int, elapsed: float) -> Dict[str, object]:
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(found),
        "path": to_coordinate_list(path),
        "explored_nodes_count": int(explored),
        "path_length": max(len(path) - 1, 0),
        "search_time": float(elapsed),
        "algorithm": algorithm,
    }


def reachable(maze: np.ndarray, start: Coordinate, end: Coordinate) -> bool:
    """Return True if end can be reached from start through passages."""
    grid = maze.tolist()
    rows, cols = maze.shape
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for nb in passable_neighbors(grid, rows, cols, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False


def count_components(maze: np.ndarray) -> int:
    """Count connected regions of passage cells."""
    grid = maze.tolist()
    rows, cols = maze.shape
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == PASSAGE and not seen[r][c]:
                count += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    node = stack.pop()
                    for nr, nc in passable_neighbors(grid, rows, cols, node):
                        if not seen[nr][nc]:
                            seen[nr][nc] = True
                            stack.append((nr, nc))
    return count


def cell_grid_shape(rows: int, cols: int) -> Coordinate:
    """Number of logical cells that fit in a rows x cols maze."""
    return (rows - 1) // 2, (cols - 1) // 2


def cell_to_matrix(cell: Coordinate) -> Coordinate:
    """Map a logical cell index to its matrix position."""
    return 2 * cell[0] + 1, 2 * cell[1] + 1


def start_cell_from_point(point: Coordinate, rows: int, cols: int) -> Coordinate:
    """Map a matrix point to the logical cell that contains it."""
    cell_rows, cell_cols = cell_grid_shape(rows, cols)
    r, c = point
    return min(r // 2, cell_rows - 1), min(c // 2, cell_cols - 1)
