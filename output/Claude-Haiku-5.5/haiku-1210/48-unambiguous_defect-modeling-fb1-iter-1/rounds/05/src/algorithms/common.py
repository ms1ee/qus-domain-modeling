"""Shared helpers for maze representation, validation and graph search.

Maze encoding: 0 = open path cell, 1 = wall. Coordinates use [row, column].
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from collections import deque  # noqa: E402
from typing import Dict, Iterator, List, Sequence, Tuple  # noqa: E402

import numpy as np  # noqa: E402

from config import PATH, WALL  # noqa: E402

Coord = Tuple[int, int]

# Order: North, South, West, East
DIRECTIONS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPPOSITE_INDEX: Tuple[int, ...] = (1, 0, 3, 2)
# Channel indices inside the cell state array (channel 0 = visited flag)
CHANNEL_SOUTH = 2  # 1 + index of (1, 0)
CHANNEL_EAST = 4   # 1 + index of (0, 1)


def validate_size(size) -> Tuple[int, int]:
    """Validate a maze size given as an int or a (rows, cols) pair."""
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError("size must be a positive integer or a (rows, cols) pair")
        rows, cols = size[0], size[1]
    else:
        rows = cols = size
    for name, value in (("rows", rows), ("cols", cols)):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"maze {name} must be an integer, got {type(value).__name__}")
        if value <= 0:
            raise ValueError(f"maze {name} must be positive, got {value}")
    return int(rows), int(cols)


def normalize_matrix(maze_matrix) -> np.ndarray:
    """Convert input to a 2-D uint8 maze array containing only 0 and 1.

    Raises:
        ValueError: For None, empty, wrong dimensionality or invalid values.
        TypeError: For non-numeric content.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # numpy raises several exception types
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if not np.all((arr == 0) | (arr == 1)):
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return arr.astype(np.uint8)


def normalize_point(point, rows: int, cols: int, name: str = "point") -> Coord:
    """Validate a [row, column] point against maze bounds and return a tuple."""
    if point is None:
        raise ValueError(f"{name} is required")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a [row, column] pair")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] pair") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, column]")
    coords: List[int] = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return (row, col)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search; return (maze, start, end)."""
    maze = normalize_matrix(maze_matrix)
    rows, cols = maze.shape
    start = normalize_point(start_point, rows, cols, "start_point")
    end = normalize_point(end_point, rows, cols, "end_point")
    if maze[start] == WALL:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] == WALL:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def neighbors(node: Coord, rows: int, cols: int) -> Iterator[Coord]:
    """Yield in-bounds 4-connected neighbours of a node."""
    row, col = node
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield (n_row, n_col)


def reconstruct_path(parents: Dict[Coord, object], end: Coord) -> List[Coord]:
    """Rebuild a path from a parent map (start maps to None)."""
    path: List[Coord] = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def path_to_list(path: Sequence[Coord]) -> List[List[int]]:
    """Convert path tuples to [row, column] lists of Python ints."""
    return [[int(row), int(col)] for row, col in path]


def make_search_result(found: bool, path: Sequence[Coord], explored: int,
                       search_time: float) -> dict:
    """Build the standard search result dictionary."""
    coords = path_to_list(path)
    return {
        "found_solution": bool(found),
        "path": coords,
        "explored_nodes_count": int(explored),
        "path_length": len(coords),
        "search_time": float(search_time),
    }


def bfs_distances(maze: np.ndarray, start: Coord) -> Dict[Coord, int]:
    """Return shortest step distances from start to all reachable open cells."""
    rows, cols = maze.shape
    grid = maze.tolist()  # plain Python lists are much faster to index than numpy
    dist: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(node, rows, cols):
            if grid[nb[0]][nb[1]] == PATH and nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist


def count_open_regions(maze: np.ndarray) -> int:
    """Count connected components of open cells."""
    rows, cols = maze.shape
    grid = maze.tolist()
    seen = [[False] * cols for _ in range(rows)]
    regions = 0
    for row in range(rows):
        for col in range(cols):
            if grid[row][col] == PATH and not seen[row][col]:
                regions += 1
                seen[row][col] = True
                stack = [(row, col)]
                while stack:
                    node = stack.pop()
                    for nb in neighbors(node, rows, cols):
                        if grid[nb[0]][nb[1]] == PATH and not seen[nb[0]][nb[1]]:
                            seen[nb[0]][nb[1]] = True
                            stack.append(nb)
    return regions


def find_removable_walls(maze: np.ndarray) -> List[Coord]:
    """Return interior wall cells that have open neighbours on opposite sides."""
    rows, cols = maze.shape
    if rows < 3 or cols < 3:
        return []
    open_mask = maze == PATH
    up = open_mask[:-2, 1:-1]
    down = open_mask[2:, 1:-1]
    left = open_mask[1:-1, :-2]
    right = open_mask[1:-1, 2:]
    opposite_open = (up & down) | (left & right)
    candidates = np.zeros((rows, cols), dtype=bool)
    candidates[1:-1, 1:-1] = (~open_mask[1:-1, 1:-1]) & opposite_open
    rs, cs = np.nonzero(candidates)
    return [(int(r), int(c)) for r, c in zip(rs, cs)]


def cell_grid_shape(rows: int, cols: int) -> Tuple[int, int]:
    """Number of logical maze cells per axis (cells sit at even indices)."""
    return (rows + 1) // 2, (cols + 1) // 2


def new_cell_state(cell_rows: int, cell_cols: int) -> np.ndarray:
    """State vector of depth 5: [visited, north wall, south wall, west wall, east wall]."""
    state = np.ones((cell_rows, cell_cols, 5), dtype=np.uint8)
    state[:, :, 0] = 0
    return state


def snap_to_cell(point: Coord, cell_rows: int, cell_cols: int) -> Coord:
    """Map a matrix coordinate to the logical cell that contains it."""
    return (min(point[0] // 2, cell_rows - 1), min(point[1] // 2, cell_cols - 1))


def walls_to_maze(state: np.ndarray, rows: int, cols: int) -> np.ndarray:
    """Convert the cell state array into a rows x cols uint8 maze matrix."""
    cell_rows, cell_cols = state.shape[0], state.shape[1]
    maze = np.full((rows, cols), WALL, dtype=np.uint8)
    for i in range(cell_rows):
        for j in range(cell_cols):
            maze[2 * i, 2 * j] = PATH
            if j + 1 < cell_cols and state[i, j, CHANNEL_EAST] == 0:
                maze[2 * i, 2 * j + 1] = PATH
            if i + 1 < cell_rows and state[i, j, CHANNEL_SOUTH] == 0:
                maze[2 * i + 1, 2 * j] = PATH
    return maze


def ensure_open_start(maze: np.ndarray, start: Coord) -> None:
    """Open the requested start cell while keeping the maze connected.

    Positions where both coordinates are odd are pillars that are not
    connected to any passage, so the passage above them is opened too. That
    passage joins two lattice cells that are already connected, so no new
    open region is created.
    """
    row, col = start
    if row % 2 == 1 and col % 2 == 1:
        maze[row, col] = PATH
        maze[row - 1, col] = PATH
    else:
        maze[row, col] = PATH


def choose_end_point(maze: np.ndarray, start: Coord) -> List[int]:
    """Pick the open cell farthest (in path steps) from start; ties go to the last found."""
    dist = bfs_distances(maze, start)
    best_node, best_dist = start, -1
    for node, value in dist.items():
        if value >= best_dist:
            best_node, best_dist = node, value
    return [int(best_node[0]), int(best_node[1])]
