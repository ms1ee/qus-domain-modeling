"""Shared grid helpers.

Conventions:
    * maze matrices are 2-D numpy arrays; 1 = open path, 0 = wall
    * coordinates are always [row, col]; paths are lists of [row, col] lists
"""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Tuple

import numpy as np

OPEN = 1
WALL = 0
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPPOSITE: Tuple[int, ...] = (1, 0, 3, 2)

Coord = Tuple[int, int]


def normalize_algorithm(name: Any) -> Optional[str]:
    """Normalize algorithm names: 'A*', 'A-Star', 'a_star' -> 'astar'; 'DFS' -> 'dfs'."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace("*", "star")
    return "".join(ch for ch in key if ch.isalnum())


def coerce_point(point: Any) -> Optional[Coord]:
    """Convert a [row, col] pair of integers to a tuple of ints; None if invalid."""
    if point is None or isinstance(point, (str, bytes)):
        return None
    try:
        items = list(point)
    except TypeError:
        return None
    if len(items) != 2:
        return None
    coords: List[int] = []
    for value in items:
        if isinstance(value, (bool, np.bool_)):
            return None
        if isinstance(value, (int, np.integer)):
            coords.append(int(value))
        elif isinstance(value, (float, np.floating)) and float(value).is_integer():
            coords.append(int(value))
        else:
            return None
    return coords[0], coords[1]


def ensure_grid(maze_matrix: Any) -> np.ndarray:
    """Convert input to a 2-D numeric ndarray or raise ValueError with a clear message."""
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    try:
        grid = np.asarray(maze_matrix)
    except Exception as exc:  # numpy raises various exception types for ragged input
        raise ValueError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if grid.size == 0:
        raise ValueError("maze_matrix is empty")
    if grid.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {grid.ndim} dimensions")
    if grid.dtype.kind not in "biuf":
        raise ValueError(f"maze_matrix must be numeric, got dtype {grid.dtype}")
    return grid


def in_bounds(shape: Tuple[int, ...], point: Coord) -> bool:
    """Return True when point lies inside a 2-D grid of the given shape."""
    r, c = point
    return 0 <= r < shape[0] and 0 <= c < shape[1]


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any) -> Tuple[np.ndarray, Coord, Coord]:
    """Validate solver inputs and return (grid, start, end)."""
    grid = ensure_grid(maze_matrix)
    start = coerce_point(start_point)
    if start is None:
        raise ValueError(f"start_point must be a [row, col] pair of integers, got {start_point!r}")
    end = coerce_point(end_point)
    if end is None:
        raise ValueError(f"end_point must be a [row, col] pair of integers, got {end_point!r}")
    if not in_bounds(grid.shape, start):
        raise ValueError(f"start_point {list(start)} is out of bounds for maze shape {grid.shape}")
    if not in_bounds(grid.shape, end):
        raise ValueError(f"end_point {list(end)} is out of bounds for maze shape {grid.shape}")
    if grid[start] != OPEN:
        raise ValueError(f"start_point {list(start)} is a wall, not an open cell")
    return grid, start, end


def neighbors(grid: np.ndarray, node: Coord) -> Iterator[Coord]:
    """Yield in-bounds open 4-neighbours of node."""
    r, c = node
    rows, cols = grid.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == OPEN:
            yield (nr, nc)


def reconstruct_path(parent: Dict[Coord, Coord], start: Coord, end: Coord) -> List[List[int]]:
    """Rebuild the start->end path from a parent map as a list of [row, col] lists."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return [[int(r), int(c)] for r, c in path]


def count_components(grid: np.ndarray) -> int:
    """Count connected regions of open cells."""
    visited = np.zeros(grid.shape, dtype=bool)
    components = 0
    for r, c in np.argwhere(grid == OPEN):
        start = (int(r), int(c))
        if visited[start]:
            continue
        components += 1
        visited[start] = True
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for nb in neighbors(grid, node):
                if not visited[nb]:
                    visited[nb] = True
                    queue.append(nb)
    return components


def open_cells_connected(grid: np.ndarray) -> bool:
    """True when all open cells form at most one connected region."""
    return count_components(grid) <= 1


def resolve_size(size: Any) -> Coord:
    """Validate maze size.

    Accepts an integer n (meaning an n x n matrix) or a (rows, cols) pair.
    Both dimensions must be at least 3.
    """
    if isinstance(size, (int, np.integer)) and not isinstance(size, (bool, np.bool_)):
        h = w = int(size)
    else:
        dims = coerce_point(size)
        if dims is None:
            raise ValueError(f"size must be an integer or a (rows, cols) pair of integers, got {size!r}")
        h, w = dims
    if h < 3 or w < 3:
        raise ValueError(f"size dimensions must be at least 3, got {[h, w]}")
    return h, w


def cell_dimensions(size: Coord) -> Coord:
    """Number of logical cells (rows, cols) that fit into a matrix of the given size."""
    h, w = size
    return (h - 1) // 2, (w - 1) // 2


def _nearest_odd_index(index: int, cells: int) -> int:
    """Nearest matrix index that is a logical cell (odd), kept inside the cell area."""
    if index % 2 == 1:
        target = index
    else:
        target = index - 1 if index - 1 >= 1 else index + 1
    return min(target, 2 * cells - 1)


def plan_start(start_point: Any, size: Coord) -> Tuple[List[int], Coord, Coord]:
    """Plan the start of a generated maze.

    Returns (requested start as [row, col], logical cell index (cr, cc), matrix target (tr, tc)).
    The requested start is opened and connected to the target cell by carve_connection.
    """
    pt = coerce_point(start_point)
    if pt is None:
        raise ValueError(f"start_point must be a [row, col] pair of integers, got {start_point!r}")
    if not in_bounds(size, pt):
        raise ValueError(f"start_point {list(pt)} is out of bounds for maze size {list(size)}")
    rc, cc = cell_dimensions(size)
    tr = _nearest_odd_index(pt[0], rc)
    tc = _nearest_odd_index(pt[1], cc)
    return [pt[0], pt[1]], ((tr - 1) // 2, (tc - 1) // 2), (tr, tc)


def carve_connection(full: np.ndarray, start: Coord, target: Coord) -> None:
    """Open an L-shaped corridor from start to target (matrix coordinates) in place."""
    r, c = start
    tr, tc = target
    full[r, c] = OPEN
    step = 1 if tr > r else -1
    while r != tr:
        r += step
        full[r, c] = OPEN
    step = 1 if tc > c else -1
    while c != tc:
        c += step
        full[r, c] = OPEN


def pad_to_size(base: np.ndarray, size: Coord) -> np.ndarray:
    """Pad a cell-layout matrix with walls (bottom/right) so it has exactly `size`."""
    h, w = size
    out = np.full((h, w), WALL, dtype=np.uint8)
    out[: base.shape[0], : base.shape[1]] = base
    return out


def end_point_for(size: Coord) -> List[int]:
    """Default end point: the bottom-right logical cell."""
    rc, cc = cell_dimensions(size)
    return [2 * rc - 1, 2 * cc - 1]
