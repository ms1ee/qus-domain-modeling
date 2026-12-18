"""Shared helpers for maze generation, search and connectivity checks."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, Iterator, List, Optional, Tuple

import numpy as np

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
Point = Tuple[int, int]


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False


def as_matrix(maze_matrix: Any, name: str = "maze_matrix") -> np.ndarray:
    """Convert input to a non-empty 2D numeric numpy array.

    Raises:
        ValueError: With a descriptive message on any violation.
    """
    if maze_matrix is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(maze_matrix, (str, bytes)):
        raise ValueError(f"{name} must be a matrix, got a string")
    try:
        grid = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{name} could not be converted to an array: {exc}") from exc
    if grid.size == 0:
        raise ValueError(f"{name} is empty")
    if grid.ndim != 2:
        raise ValueError(f"{name} must be 2-dimensional, got {grid.ndim} dimensions")
    if grid.dtype.kind not in "biuf":
        raise ValueError(f"{name} must contain numeric values, got dtype {grid.dtype}")
    return grid


def parse_point(point: Any, shape: Tuple[int, int], name: str = "point") -> Point:
    """Validate a [row, col] coordinate against a matrix shape.

    Returns:
        A tuple (row, col) of Python ints.

    Raises:
        ValueError: If the point is malformed or out of bounds.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates, got {point!r}")
    coords = []
    for value in items:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}")
    return (row, col)


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any) -> Tuple[np.ndarray, Point, Point]:
    """Validate search inputs and return (open_mask, start, end).

    ``open_mask`` is a boolean array that is True for open (0) cells.
    """
    grid = as_matrix(maze_matrix)
    if not np.isin(grid, [0, 1]).all():
        raise ValueError("maze_matrix may only contain 0 (open) and 1 (wall) values")
    open_mask = grid == 0
    start = parse_point(start_point, grid.shape, "start_point")
    end = parse_point(end_point, grid.shape, "end_point")
    if not open_mask[start]:
        raise ValueError(f"start_point {list(start)} is a wall")
    if not open_mask[end]:
        raise ValueError(f"end_point {list(end)} is a wall")
    return open_mask, start, end


def neighbors(open_mask: np.ndarray, node: Point) -> Iterator[Point]:
    """Yield open 4-connected neighbours of ``node``."""
    rows, cols = open_mask.shape
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
            yield (nr, nc)


def build_path(parent: Dict[Point, Point], start: Point, end: Point) -> List[List[int]]:
    """Reconstruct a [row, col] path from parent pointers."""
    path: List[List[int]] = []
    node: Optional[Point] = end
    while True:
        path.append([node[0], node[1]])
        if node == start:
            break
        node = parent.get(node)
        if node is None:
            return []
    path.reverse()
    return path


def make_result(found: bool, parent: Dict[Point, Point], start: Point, end: Point, explored: int, t0: float) -> SearchResult:
    """Build a SearchResult from search state."""
    elapsed = time.perf_counter() - t0
    path = build_path(parent, start, end) if found else []
    return SearchResult(
        path=path,
        nodes_explored=int(explored),
        search_time=elapsed,
        path_length=len(path),
        found=bool(found and path),
    )


def reachable_mask(open_mask: np.ndarray, start: Point) -> np.ndarray:
    """Return a boolean mask of open cells reachable from ``start``."""
    seen = np.zeros(open_mask.shape, dtype=bool)
    if not open_mask[start]:
        return seen
    queue: Deque[Point] = deque([start])
    seen[start] = True
    while queue:
        node = queue.popleft()
        for nb in neighbors(open_mask, node):
            if not seen[nb]:
                seen[nb] = True
                queue.append(nb)
    return seen


def count_components(open_mask: np.ndarray) -> int:
    """Count connected regions of open cells."""
    remaining = np.array(open_mask, dtype=bool, copy=True)
    count = 0
    while True:
        idx = np.argwhere(remaining)
        if idx.size == 0:
            break
        start = (int(idx[0][0]), int(idx[0][1]))
        region = reachable_mask(remaining, start)
        remaining &= ~region
        count += 1
    return count


def bfs_distances(open_mask: np.ndarray, start: Point) -> np.ndarray:
    """Return step distances from ``start`` (-1 for unreachable cells)."""
    dist = np.full(open_mask.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue: Deque[Point] = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(open_mask, node):
            if dist[nb] < 0:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return dist
