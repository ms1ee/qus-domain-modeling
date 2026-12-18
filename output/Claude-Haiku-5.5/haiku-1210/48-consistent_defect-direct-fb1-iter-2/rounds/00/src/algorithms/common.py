"""Shared helpers for maze generation, solving, validation and analysis.

Conventions:
    * Maze matrix: 2-D numpy array, 0 = path (passable), 1 = wall.
    * Coordinates: [row, column]; internally represented as (row, col) tuples.
"""

from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

Coord = Tuple[int, int]

PATH_VALUE: int = 0
WALL_VALUE: int = 1

# Neighbour order: up, down, left, right.
DIRECTIONS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

ALGORITHM_ALIASES: Dict[str, str] = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def _as_int(value: Any, name: str) -> int:
    """Convert an integer-like value to int, rejecting bools and floats."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must contain only integers, got {value!r}")
    return int(value)


def parse_size(size: Any) -> Coord:
    """Parse a maze size given as an int or a (rows, cols) pair."""
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    else:
        try:
            seq = list(size)
        except TypeError as exc:
            raise TypeError("size must be an integer or a (rows, cols) pair") from exc
        if len(seq) != 2:
            raise ValueError("size must contain exactly two values (rows, cols)")
        rows = _as_int(seq[0], "size")
        cols = _as_int(seq[1], "size")
    if rows < 1 or cols < 1:
        raise ValueError(f"size must be positive, got ({rows}, {cols})")
    return rows, cols


def parse_point(point: Any, name: str = "point") -> Coord:
    """Parse a [row, column] coordinate into a tuple of ints."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        seq = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] sequence") from exc
    if len(seq) != 2:
        raise ValueError(f"{name} must have exactly two components [row, column]")
    return _as_int(seq[0], name), _as_int(seq[1], name)


def check_in_bounds(point: Coord, rows: int, cols: int, name: str = "point") -> None:
    """Raise ValueError if the coordinate lies outside the maze."""
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for a maze of shape ({rows}, {cols})"
        )


def check_maze_matrix(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return it as a numpy array.

    Raises TypeError for non-numeric / wrongly typed input and ValueError for
    empty, wrongly shaped or out-of-range matrices.
    """
    if not isinstance(maze_matrix, np.ndarray):
        try:
            maze_matrix = np.asarray(maze_matrix)
        except Exception as exc:  # pragma: no cover - defensive
            raise TypeError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
    if maze_matrix.dtype.kind not in "biuf":
        raise TypeError(f"maze_matrix must contain numeric values, got dtype {maze_matrix.dtype}")
    if not np.isin(maze_matrix, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return maze_matrix


def iter_neighbors(r: int, c: int, rows: int, cols: int) -> Iterator[Coord]:
    """Yield in-bounds neighbours of (r, c) in the canonical direction order."""
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            yield nr, nc


def passable_grid(maze_matrix: np.ndarray) -> List[List[bool]]:
    """Return a Python list-of-lists where True marks a passable cell."""
    return (maze_matrix == PATH_VALUE).tolist()


def neighbors_of(node: Coord, grid: List[List[bool]], rows: int, cols: int) -> Iterator[Coord]:
    """Yield passable neighbours of a node."""
    r, c = node
    for nr, nc in iter_neighbors(r, c, rows, cols):
        if grid[nr][nc]:
            yield nr, nc


def prepare_search(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[List[List[bool]], int, int, Coord, Coord]:
    """Validate inputs for a search and build the passable grid.

    Returns (grid, rows, cols, start, end).
    """
    m = check_maze_matrix(maze_matrix)
    rows, cols = m.shape
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_in_bounds(start, rows, cols, "start_point")
    check_in_bounds(end, rows, cols, "end_point")
    if m[start[0], start[1]] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall")
    if m[end[0], end[1]] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall")
    return passable_grid(m), rows, cols, start, end


def bfs_distances(grid: List[List[bool]], rows: int, cols: int, start: Coord) -> Dict[Coord, int]:
    """Breadth-first distances from start to every reachable passable cell."""
    dist: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for nb in neighbors_of(cur, grid, rows, cols):
            if nb not in dist:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return dist


def count_components(maze_matrix: np.ndarray) -> int:
    """Count 4-connected components of path cells."""
    grid = passable_grid(maze_matrix)
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                count += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    cur = stack.pop()
                    for nb in neighbors_of(cur, grid, rows, cols):
                        if not seen[nb[0]][nb[1]]:
                            seen[nb[0]][nb[1]] = True
                            stack.append(nb)
    return count


def cell_positions(n: int, offset: int) -> List[int]:
    """Matrix indices of lattice cells along one axis (every second index)."""
    return list(range(offset, n, 2))


def normalize_solver_name(name: Any) -> str:
    """Map a user-supplied algorithm name to 'dfs', 'bfs' or 'astar'."""
    if not isinstance(name, str):
        raise TypeError("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
    key = name.strip().lower()
    if key not in ALGORITHM_ALIASES:
        raise ValueError(f"Unsupported algorithm '{name}'. Supported: dfs, bfs, astar")
    return ALGORITHM_ALIASES[key]


def coords_to_lists(nodes: Sequence[Coord]) -> List[List[int]]:
    """Convert (row, col) tuples into [row, col] lists."""
    return [[int(r), int(c)] for r, c in nodes]


def build_result(
    algorithm: str,
    found: bool,
    path: List[Coord],
    explored: int,
    path_length: int,
    elapsed: float,
) -> Dict[str, Any]:
    """Build the standard solver result dictionary."""
    return {
        "success": True,
        "error": None,
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": coords_to_lists(path),
        "explored_nodes_count": int(explored),
        "path_length": int(path_length),
        "search_time": float(elapsed),
    }


def build_error_result(algorithm: Optional[str], message: str) -> Dict[str, Any]:
    """Build a standard error result dictionary."""
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
    }
