"""Shared helpers for maze generators, solvers and validators."""

from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from config import MAX_MAZE_SIZE, MIN_MAZE_SIZE, PATH_VALUE, WALL_VALUE

Point = Tuple[int, int]

# Four-connected neighbourhood: up, down, left, right.
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_size(size: Any) -> Tuple[int, int]:
    """Convert a size specification into a (rows, cols) tuple.

    Accepts a positive integer (square maze) or a 2-element sequence.
    Raises ValueError with a descriptive message for invalid input.
    """
    if isinstance(size, (bool, np.bool_)):
        raise ValueError("size must be an integer or a (rows, cols) pair, not a boolean")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        values = []
        for item in size:
            if isinstance(item, (bool, np.bool_)) or not isinstance(item, (int, np.integer)):
                raise ValueError(f"size entries must be integers, got {item!r}")
            values.append(int(item))
        rows, cols = values
    else:
        raise ValueError("size must be an integer or a (rows, cols) pair")

    for name, value in (("rows", rows), ("cols", cols)):
        if value < MIN_MAZE_SIZE:
            raise ValueError(
                f"maze {name} must be at least {MIN_MAZE_SIZE}, got {value} "
                "(negative or too small sizes are not allowed)"
            )
        if value > MAX_MAZE_SIZE:
            raise ValueError(f"maze {name} must not exceed {MAX_MAZE_SIZE}, got {value}")
    return rows, cols


def normalize_point(point: Any, name: str = "point") -> List[int]:
    """Convert a point into a plain ``[row, column]`` list of Python ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        arr = np.asarray(point)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} cannot be interpreted as coordinates: {exc}") from exc
    if arr.shape != (2,):
        raise ValueError(f"{name} must be a [row, column] pair, got shape {arr.shape}")
    if not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"{name} must contain integers, got dtype {arr.dtype}")
    return [int(arr[0]), int(arr[1])]


def ensure_maze_array(maze_matrix: Any, name: str = "maze_matrix") -> np.ndarray:
    """Return *maze_matrix* as a validated 2-D integer ndarray of 0/1 values.

    Raises ValueError for None, empty, non-2D, non-integer, non-numeric or
    out-of-range (not 0/1) matrices.
    """
    if maze_matrix is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} cannot be converted to a numeric array: {exc}") from exc
    if arr.size == 0:
        raise ValueError(f"{name} is empty")
    if arr.ndim != 2:
        raise ValueError(f"{name} must be 2-dimensional, got {arr.ndim} dimensions")
    if not np.issubdtype(arr.dtype, np.number):
        raise ValueError(f"{name} contains non-numeric values (dtype {arr.dtype})")
    if not np.issubdtype(arr.dtype, np.integer):
        raise ValueError(f"{name} must have an integer dtype (e.g. uint8), got {arr.dtype}")
    if not np.isin(arr, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError(f"{name} may only contain 0 (path) and 1 (wall) values")
    return arr


def check_point(arr: np.ndarray, point: Any, name: str) -> List[int]:
    """Normalize *point* and verify it is inside the maze and on a path cell."""
    p = normalize_point(point, name)
    rows, cols = arr.shape
    if not (0 <= p[0] < rows and 0 <= p[1] < cols):
        raise ValueError(f"{name} {p} is out of bounds for maze of shape {rows}x{cols}")
    if arr[p[0], p[1]] != PATH_VALUE:
        raise ValueError(f"{name} {p} is a wall cell, not a path cell")
    return p


def check_endpoints(arr: np.ndarray, start_point: Any, end_point: Any) -> Tuple[List[int], List[int]]:
    """Validate start and end coordinates for a maze array."""
    start = check_point(arr, start_point, "start_point")
    end = check_point(arr, end_point, "end_point")
    return start, end


def get_neighbors(arr: np.ndarray, row: int, col: int) -> List[Point]:
    """Return open (path) four-neighbours of a cell as (row, col) tuples."""
    rows, cols = arr.shape
    result: List[Point] = []
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row = row + d_row
        n_col = col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and arr[n_row, n_col] == PATH_VALUE:
            result.append((n_row, n_col))
    return result


def reconstruct_path(parent: Dict[Point, Optional[Point]], end: Point) -> List[List[int]]:
    """Walk parent links from *end* back to the start.

    Returns the path as a list of ``[row, col]`` lists ordered from end to start.
    """
    path: List[List[int]] = []
    node: Optional[Point] = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent.get(node)
    return path


def build_result(
    found: bool,
    path: List[List[int]],
    explored_count: int,
    search_time: float,
    visit_order: List[List[int]],
) -> Dict[str, Any]:
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "path_length": len(path),
        "explored_nodes_count": int(explored_count),
        "search_time": float(search_time),
        "visit_order": visit_order,
    }


def farthest_open_cell(arr: np.ndarray, start: Sequence[int]) -> List[int]:
    """Return the open cell farthest (in BFS steps) from *start*."""
    origin: Point = (int(start[0]), int(start[1]))
    queue = deque([origin])
    seen = {origin}
    last = origin
    while queue:
        node = queue.popleft()
        last = node
        for nb in get_neighbors(arr, node[0], node[1]):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return [last[0], last[1]]


def is_reachable(arr: np.ndarray, start: Sequence[int], end: Sequence[int]) -> bool:
    """Return True when *end* can be reached from *start* through path cells."""
    origin: Point = (int(start[0]), int(start[1]))
    target: Point = (int(end[0]), int(end[1]))
    queue = deque([origin])
    seen = {origin}
    while queue:
        node = queue.popleft()
        if node == target:
            return True
        for nb in get_neighbors(arr, node[0], node[1]):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False


def count_components(arr: np.ndarray) -> int:
    """Count four-connected components of open (path) cells."""
    open_mask = arr == PATH_VALUE
    seen = np.zeros(arr.shape, dtype=bool)
    components = 0
    for row, col in np.argwhere(open_mask).tolist():
        if seen[row, col]:
            continue
        components += 1
        seen[row, col] = True
        stack = [(row, col)]
        while stack:
            node = stack.pop()
            for nb in get_neighbors(arr, node[0], node[1]):
                if not seen[nb[0], nb[1]]:
                    seen[nb[0], nb[1]] = True
                    stack.append(nb)
    return components
