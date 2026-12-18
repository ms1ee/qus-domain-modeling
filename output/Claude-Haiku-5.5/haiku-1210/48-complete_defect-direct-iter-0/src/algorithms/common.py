"""Shared helpers for maze generation, solving and connectivity analysis.

Coordinate convention: every point is a ``[row, column]`` pair in matrix
coordinates. Matrix cells equal to ``WALL`` (1) are impassable and cells equal
to ``PATH`` (0) are open.
"""

from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Tuple

import numpy as np

from config import DIRECTIONS, PATH, WALL

Point = Tuple[int, int]


def to_point(point: Any, name: str = "point") -> Point:
    """Convert a ``[row, column]`` pair into a tuple of Python ints.

    Raises:
        TypeError: if the coordinates are not integers.
        ValueError: if the point is not a two-element pair.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return (coords[0], coords[1])


def to_matrix(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return it as a uint8 numpy array (copy).

    Raises:
        ValueError: for None, empty, non-2D or out-of-range (not 0/1) matrices.
        TypeError: for non-numeric or unconvertible inputs.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    if isinstance(maze_matrix, (str, bytes, dict, set)):
        raise TypeError(
            f"maze matrix must be a numpy.ndarray or nested list, got {type(maze_matrix).__name__}"
        )
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - numpy raises several exception types
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
        raise ValueError("maze matrix contains NaN or infinite values")
    if not np.isin(arr, (WALL, PATH)).all():
        raise ValueError("maze matrix values must be only 0 (open path) or 1 (wall)")
    return arr.astype(np.uint8)


def in_bounds(shape: Tuple[int, int], point: Point) -> bool:
    """Return True if ``point`` lies inside a matrix of the given shape."""
    return 0 <= point[0] < shape[0] and 0 <= point[1] < shape[1]


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any):
    """Validate inputs for a search and return ``(maze, start, end)``.

    Raises ValueError/TypeError with descriptive messages on invalid input.
    """
    maze = to_matrix(maze_matrix)
    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(maze.shape, point):
            raise ValueError(
                f"{name} {list(point)} is out of bounds for maze shape {maze.shape}"
            )
        if maze[point] == WALL:
            raise ValueError(f"{name} {list(point)} is a wall cell")
    return maze, start, end


def neighbors(maze: np.ndarray, node: Point) -> Iterator[Point]:
    """Yield the open four-neighbours of ``node``."""
    rows, cols = maze.shape
    r, c = node
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == PATH:
            yield (nr, nc)


def reconstruct_path(parents: Dict[Point, Optional[Point]], end: Point) -> List[Point]:
    """Rebuild the path from start to ``end`` by following parent links."""
    path: List[Point] = []
    node: Optional[Point] = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def build_result(found: bool, path: List[Point], explored: int, elapsed: float) -> Dict[str, Any]:
    """Build the standard solver result dictionary.

    ``path_length`` is the number of coordinates on the path (cells, including
    start and end). ``search_time`` is in seconds.
    """
    coords = [[int(r), int(c)] for r, c in path] if found else []
    return {
        "found_solution": bool(found),
        "path": coords,
        "explored_nodes_count": int(explored),
        "path_length": len(coords),
        "search_time": float(elapsed),
        "error": None,
    }


def count_open_regions(maze: np.ndarray) -> int:
    """Return the number of connected components formed by open cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    regions = 0
    for r in range(rows):
        for c in range(cols):
            if maze[r, c] == PATH and not seen[r, c]:
                regions += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for nb in neighbors(maze, node):
                        if not seen[nb]:
                            seen[nb] = True
                            queue.append(nb)
    return regions


def reachable(maze: np.ndarray, start: Point, end: Point) -> bool:
    """Return True if ``end`` can be reached from ``start`` through open cells."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for nb in neighbors(maze, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return False


def new_maze(rows: int, cols: int) -> np.ndarray:
    """Create a fully walled matrix for a ``rows`` x ``cols`` cell grid.

    The matrix shape is ``(2*rows+1, 2*cols+1)``: cells live at odd
    coordinates and walls between cells live at even/odd mixed coordinates.
    """
    return np.full((2 * rows + 1, 2 * cols + 1), WALL, dtype=np.uint8)


def carve_cell(maze: np.ndarray, r: int, c: int) -> None:
    """Open the cell ``(r, c)`` of the cell grid."""
    maze[2 * r + 1, 2 * c + 1] = PATH


def carve_between(maze: np.ndarray, r: int, c: int, nr: int, nc: int) -> None:
    """Open the wall between adjacent cells ``(r, c)`` and ``(nr, nc)`` and the target cell."""
    carve_cell(maze, nr, nc)
    maze[r + nr + 1, c + nc + 1] = PATH
