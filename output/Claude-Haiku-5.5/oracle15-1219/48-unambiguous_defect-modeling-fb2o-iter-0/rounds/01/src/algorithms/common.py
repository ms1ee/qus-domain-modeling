"""Shared helpers for maze generation, solving and validation.

Conventions:
    * Maze matrices are 2-D numpy arrays; 0 = open path, 1 = wall.
    * Coordinates are [row, column] pairs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

Point = Tuple[int, int]


def check_matrix(maze_matrix: Any) -> Tuple[Optional[np.ndarray], Optional[str]]:
    """Validate basic maze matrix format.

    Returns ``(matrix_uint8, None)`` on success or ``(None, error_message)``.
    """
    if maze_matrix is None:
        return None, "maze matrix is None"
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        return None, f"maze matrix cannot be converted to an array: {exc}"
    if arr.size == 0:
        return None, "maze matrix is empty"
    if arr.ndim != 2:
        return None, f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions"
    if arr.dtype.kind not in ("b", "i", "u", "f"):
        return None, f"maze matrix must contain numeric values, got dtype {arr.dtype}"
    if not np.all(np.isin(arr, [0, 1])):
        return None, "maze matrix values must be only 0 (path) or 1 (wall)"
    return arr.astype(np.uint8), None


def parse_point(point: Any, name: str = "point") -> Tuple[Optional[Point], Optional[str]]:
    """Parse a ``[row, column]`` coordinate into a tuple of Python ints."""
    if point is None:
        return None, f"{name} is None"
    if isinstance(point, (str, bytes)):
        return None, f"{name} must be a [row, column] pair"
    try:
        seq = list(point)
    except TypeError:
        return None, f"{name} must be a [row, column] pair"
    if len(seq) != 2:
        return None, f"{name} must have exactly 2 elements [row, column], got {len(seq)}"
    coords = []
    for value in seq:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            return None, f"{name} coordinates must be integers, got {value!r}"
        coords.append(int(value))
    return (coords[0], coords[1]), None


def check_point_in_matrix(shape: Tuple[int, int], point: Point, name: str) -> Optional[str]:
    """Return an error message if ``point`` lies outside the matrix."""
    rows, cols = shape
    r, c = point
    if 0 <= r < rows and 0 <= c < cols:
        return None
    return f"{name} {[r, c]} is out of bounds for maze of size {rows}x{cols}"


def check_endpoint(matrix: np.ndarray, point: Any, name: str) -> Tuple[Optional[Point], Optional[str]]:
    """Parse and check that an endpoint is inside the maze and open."""
    coord, error = parse_point(point, name)
    if error is None:
        error = check_point_in_matrix(matrix.shape, coord, name)
    if error is None and matrix[coord[0], coord[1]] != 0:
        error = f"{name} {list(coord)} is a wall"
    return coord, error


def prepare_search(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[Optional[np.ndarray], Optional[Point], Optional[Point], Optional[str]]:
    """Validate inputs for a search. Returns (matrix, start, end, error)."""
    matrix, error = check_matrix(maze_matrix)
    if error is not None:
        return None, None, None, error
    start, error = check_endpoint(matrix, start_point, "start point")
    if error is not None:
        return None, None, None, error
    end, error = check_endpoint(matrix, end_point, "end point")
    if error is not None:
        return None, None, None, error
    return matrix, start, end, None


def open_neighbors(grid: List[List[int]], rows: int, cols: int, row: int, col: int) -> List[Point]:
    """Return open (path) neighbours of a cell in up/down/left/right order."""
    result: List[Point] = []
    for dr, dc in DIRECTIONS:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] == 0:
            result.append((nr, nc))
    return result


def flood_fill(grid: List[List[int]], rows: int, cols: int, start: Point) -> Set[Point]:
    """Return the set of open cells reachable from ``start``."""
    if grid[start[0]][start[1]] != 0:
        return set()
    seen: Set[Point] = {start}
    stack = [start]
    while stack:
        r, c = stack.pop()
        for nb in open_neighbors(grid, rows, cols, r, c):
            if nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return seen


def count_components(grid: List[List[int]], rows: int, cols: int) -> int:
    """Count separate regions of open cells."""
    seen: Set[Point] = set()
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == 0 and (r, c) not in seen:
                count += 1
                seen |= flood_fill(grid, rows, cols, (r, c))
    return count


def reconstruct_path(came_from: Dict[Point, Optional[Point]], end: Point) -> List[List[int]]:
    """Rebuild a path ``[start, ..., end]`` from parent pointers."""
    path: List[List[int]] = []
    node: Optional[Point] = end
    while node is not None:
        path.append([node[0], node[1]])
        node = came_from.get(node)
    path.reverse()
    return path


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    found_solution: bool = False
    error: Optional[str] = None

    @property
    def path_length(self) -> int:
        """Number of cells in the path (0 when no path was found)."""
        return len(self.path)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to the dictionary format used by PathFinder."""
        return {
            "found_solution": self.found_solution,
            "path": [list(p) for p in self.path],
            "explored_nodes_count": int(self.nodes_explored),
            "path_length": self.path_length,
            "search_time": float(self.search_time),
            "error": self.error,
        }
