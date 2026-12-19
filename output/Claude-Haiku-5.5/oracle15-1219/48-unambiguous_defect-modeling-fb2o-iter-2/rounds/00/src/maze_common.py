"""Shared grid helpers.

Conventions:
    * maze matrices are 2-D numpy arrays; 0 = open passage, 1 = wall
    * coordinates are always [row, col] (tuples of Python ints internally)
"""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Tuple

import numpy as np

OPEN = 0
WALL = 1
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
OPPOSITE: Tuple[int, ...] = (1, 0, 3, 2)

Coord = Tuple[int, int]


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


def reconstruct_path(parent: Dict[Coord, Coord], start: Coord, end: Coord) -> List[Coord]:
    """Rebuild the start->end path from a parent map."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return path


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
    """Validate maze size (rows, cols); both dimensions must be at least 3."""
    dims = coerce_point(size)
    if dims is None:
        raise ValueError(f"size must be a (rows, cols) pair of integers, got {size!r}")
    h, w = dims
    if h < 3 or w < 3:
        raise ValueError(f"size dimensions must be at least 3, got {list(dims)}")
    return h, w


def cell_dimensions(size: Coord) -> Coord:
    """Number of logical cells (rows, cols) that fit into a matrix of the given size."""
    h, w = size
    return (h - 1) // 2, (w - 1) // 2


def resolve_start_cell(start_point: Any, size: Coord) -> Coord:
    """Map a matrix-coordinate start point to the logical cell index (snapped into range)."""
    pt = coerce_point(start_point)
    if pt is None:
        raise ValueError(f"start_point must be a [row, col] pair of integers, got {start_point!r}")
    if not in_bounds(size, pt):
        raise ValueError(f"start_point {list(pt)} is out of bounds for maze size {list(size)}")
    rc, cc = cell_dimensions(size)
    return min(pt[0] // 2, rc - 1), min(pt[1] // 2, cc - 1)


def pad_to_size(base: np.ndarray, size: Coord) -> np.ndarray:
    """Pad a cell-layout matrix with walls (bottom/right) so it has exactly `size`."""
    h, w = size
    out = np.ones((h, w), dtype=np.uint8)
    out[: base.shape[0], : base.shape[1]] = base
    return out


def end_point_for(size: Coord) -> List[int]:
    """Default end point: the bottom-right logical cell."""
    rc, cc = cell_dimensions(size)
    return [2 * rc - 1, 2 * cc - 1]
