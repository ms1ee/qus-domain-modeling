"""Shared helpers and result type for maze generators and search algorithms.

Conventions:
- Maze matrices are 2-D numpy arrays where 0 is an open path and 1 is a wall.
- Coordinates are [row, column] pairs.
- Solver paths are ordered from the end point back to the start point.
- path_length is the number of coordinates on the path (len(path)); 0 when no path is found.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

Point = Tuple[int, int]
DIRECTIONS: Tuple[Point, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
    visit_order: List[List[int]] = field(default_factory=list)
    error: Optional[str] = None


def normalize_point(
    point: Any, shape: Tuple[int, int], name: str
) -> Tuple[Optional[Point], Optional[str]]:
    """Validate a [row, column] point against a maze shape.

    Returns (point_tuple, None) on success or (None, error_message) on failure.
    """
    if point is None:
        return None, f"{name} is required"
    try:
        items = list(point)
    except TypeError:
        return None, f"{name} must be a [row, column] pair"
    if len(items) != 2:
        return None, f"{name} must contain exactly two values [row, column]"
    coords: List[int] = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            return None, f"{name} must contain integer coordinates, got {item!r}"
        coords.append(int(item))
    row, col = coords
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        return None, (
            f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}"
        )
    return (row, col), None


def coerce_maze(maze_matrix: Any) -> Tuple[Optional[np.ndarray], Optional[str]]:
    """Convert input to a valid 2-D 0/1 integer maze array.

    Returns (array, None) on success or (None, error_message) on failure.
    """
    if maze_matrix is None:
        return None, "maze_matrix is None"
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - report any conversion failure
        return None, f"maze_matrix cannot be converted to an array: {exc}"
    if arr.size == 0:
        return None, "maze_matrix is empty"
    if arr.ndim != 2:
        return None, f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)"
    if not (np.issubdtype(arr.dtype, np.integer) or arr.dtype == np.bool_):
        return None, f"maze_matrix must have an integer dtype, got {arr.dtype}"
    if not np.isin(arr, (0, 1)).all():
        return None, "maze_matrix contains values other than 0 and 1"
    return arr, None


def validate_search_inputs(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[Optional[np.ndarray], Optional[Point], Optional[Point], Optional[str]]:
    """Validate maze and endpoints for a search.

    Returns (array, start, end, error). error is None when inputs are valid.
    """
    arr, err = coerce_maze(maze_matrix)
    if err:
        return None, None, None, err
    start, err = normalize_point(start_point, arr.shape, "start_point")
    if err:
        return None, None, None, err
    end, err = normalize_point(end_point, arr.shape, "end_point")
    if err:
        return None, None, None, err
    if int(arr[start]) == 1:
        return None, None, None, f"start_point {list(start)} is a wall"
    if int(arr[end]) == 1:
        return None, None, None, f"end_point {list(end)} is a wall"
    return arr, start, end, None


def iter_open_neighbors(passable: List[List[bool]], node: Point):
    """Yield 4-connected neighbours of node that are passable."""
    rows = len(passable)
    cols = len(passable[0])
    row, col = node
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and passable[n_row][n_col]:
            yield (n_row, n_col)


def reconstruct_path(parents: Dict[Point, Point], start: Point, end: Point) -> List[List[int]]:
    """Walk parent links from end to start; returned list is end -> start."""
    path: List[List[int]] = [[end[0], end[1]]]
    node = end
    while node != start:
        node = parents[node]
        path.append([node[0], node[1]])
    return path


def build_result(
    parents: Dict[Point, Point],
    start: Point,
    end: Point,
    explored: int,
    order: List[List[int]],
    found: bool,
    t0: float,
) -> SearchResult:
    """Create a SearchResult from raw search state."""
    elapsed = perf_counter() - t0
    path = reconstruct_path(parents, start, end) if found else []
    return SearchResult(
        path=path,
        nodes_explored=explored,
        search_time=float(elapsed),
        path_length=len(path) if found else 0,
        found=found,
        visit_order=order,
    )


def farthest_open_cell(maze: np.ndarray, start: Point) -> Point:
    """Return the open cell reachable from start that is farthest by BFS steps."""
    passable = (np.asarray(maze) == 0).tolist()
    queue: deque = deque([start])
    seen = {start}
    last = start
    while queue:
        node = queue.popleft()
        last = node
        for nb in iter_open_neighbors(passable, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return last
