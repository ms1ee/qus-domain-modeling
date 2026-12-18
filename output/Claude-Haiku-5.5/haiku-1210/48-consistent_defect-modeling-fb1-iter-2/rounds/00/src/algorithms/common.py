"""Shared helper functions for generators, solvers and analyzers.

Coordinate convention: every coordinate is ``[row, column]``. Internally
tuples ``(row, column)`` are used; results returned to callers convert them
to lists.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

from config import PATH, WALL

Coord = Tuple[int, int]

# Up, Down, Left, Right
DIRECTIONS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def parse_coordinate(value: Any, name: str = "coordinate") -> Coord:
    """Convert a ``[row, column]`` value into a tuple of Python ints.

    Raises:
        TypeError: if the value is not a sequence of two integers.
        ValueError: if the sequence does not have exactly two elements.
    """
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if not isinstance(value, (list, tuple)):
        raise TypeError(
            f"{name} must be a list or tuple [row, column], "
            f"got {type(value).__name__}"
        )
    if len(value) != 2:
        raise ValueError(
            f"{name} must have exactly two elements [row, column], got {value!r}"
        )
    row, col = value
    for item in (row, col):
        if isinstance(item, (bool, np.bool_)) or not isinstance(
            item, (int, np.integer)
        ):
            raise TypeError(f"{name} must contain integers, got {value!r}")
    return int(row), int(col)


def validate_size(size: Any) -> int:
    """Validate a maze size (number of cells per side).

    Raises:
        TypeError: if size is not an integer.
        ValueError: if size is not a positive integer.
    """
    if isinstance(size, (bool, np.bool_)) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"size must be an integer, got {type(size).__name__}")
    if int(size) < 1:
        raise ValueError(f"size must be a positive integer, got {size}")
    return int(size)


def validate_matrix(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix used for searching or analysis.

    The matrix must be a non-empty 2-D numpy array with an integer (or bool)
    dtype whose values are only 0 (path) or 1 (wall).

    Raises:
        ValueError: for None, wrong dimensionality, empty or invalid values.
        TypeError: for non-ndarray input or non-integer dtype.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix must not be empty")
    dtype = maze_matrix.dtype
    if not (np.issubdtype(dtype, np.integer) or dtype == np.bool_):
        raise TypeError(f"maze_matrix must have an integer data type, got {dtype}")
    if not np.isin(maze_matrix, (PATH, WALL)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
    return maze_matrix


def check_endpoints(
    maze_matrix: np.ndarray, start_point: Any, end_point: Any
) -> Tuple[Coord, Coord]:
    """Parse and validate start and end coordinates against a maze.

    Raises:
        TypeError / ValueError: for malformed, out-of-bounds or wall points.
    """
    start = parse_coordinate(start_point, "start_point")
    end = parse_coordinate(end_point, "end_point")
    height, width = maze_matrix.shape
    for name, point in (("start_point", start), ("end_point", end)):
        row, col = point
        if not (0 <= row < height and 0 <= col < width):
            raise ValueError(
                f"{name} {[row, col]} is out of bounds for maze of shape "
                f"({height}, {width})"
            )
        if maze_matrix[row, col] != PATH:
            raise ValueError(f"{name} {[row, col]} is a wall cell")
    return start, end


def open_mask(maze_matrix: np.ndarray) -> np.ndarray:
    """Return a boolean matrix that is True for every path cell."""
    return maze_matrix == PATH


def open_neighbors(mask: np.ndarray, node: Coord) -> Iterator[Coord]:
    """Yield the in-bounds open 4-neighbours of ``node``."""
    row, col = node
    height, width = mask.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and mask[n_row, n_col]:
            yield (n_row, n_col)


def reconstruct_path(parent: Dict[Coord, Optional[Coord]], end: Coord) -> List[Coord]:
    """Rebuild a path by following parent links from ``end`` back to the start.

    Returns the coordinates ordered from end to start.
    """
    path: List[Coord] = []
    current: Optional[Coord] = end
    while current is not None:
        path.append(current)
        current = parent[current]
    return path


def build_search_result(
    found: bool,
    path: Sequence[Coord],
    visited_order: Sequence[Coord],
    visited_matrix: np.ndarray,
    elapsed: float,
) -> Dict[str, Any]:
    """Assemble the standard solver result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": len(visited_order),
        "path_length": len(path_list),
        "search_time": float(elapsed),
        "visited_order": [[int(r), int(c)] for r, c in visited_order],
        "visited_matrix": visited_matrix,
    }


def count_open_components(maze_matrix: np.ndarray) -> int:
    """Count the connected components formed by open (path) cells."""
    mask = open_mask(maze_matrix)
    height, width = mask.shape
    seen = np.zeros((height, width), dtype=bool)
    components = 0
    for row in range(height):
        for col in range(width):
            if not mask[row, col] or seen[row, col]:
                continue
            components += 1
            seen[row, col] = True
            queue = deque([(row, col)])
            while queue:
                node = queue.popleft()
                for neighbour in open_neighbors(mask, node):
                    if not seen[neighbour]:
                        seen[neighbour] = True
                        queue.append(neighbour)
    return components
