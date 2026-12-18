"""Shared helpers: input validation, coordinate parsing, graph utilities and result building."""

from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Tuple

import numpy as np

Coord = Tuple[int, int]
NEIGHBOR_OFFSETS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def validate_maze_array(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return it as a uint8 numpy array of 0/1 values.

    Raises ValueError with a descriptive message for any invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        if not isinstance(maze_matrix, (list, tuple)):
            raise ValueError(
                "maze matrix must be a numpy.ndarray or a nested list, "
                f"got {type(maze_matrix).__name__}"
            )
        try:
            arr = np.asarray(maze_matrix)
        except Exception as exc:  # ragged or otherwise malformed nested lists
            raise ValueError(f"maze matrix could not be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if not (np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_):
        raise ValueError(f"maze matrix contains non-numeric data (dtype {arr.dtype})")
    if not bool(np.all(np.isin(arr, (0, 1)))):
        raise ValueError("maze matrix values must be 0 (path) or 1 (wall)")
    return arr.astype(np.uint8)


def parse_point(point: Any, shape: Tuple[int, int], name: str) -> Coord:
    """Parse a [row, column] coordinate and check that it lies inside ``shape``."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] coordinate pair, got {point!r}")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
    row, col = int(point[0]), int(point[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}"
        )
    return row, col


def prepare_search_inputs(maze_matrix: Any, start_point: Any, end_point: Any
                          ) -> Tuple[np.ndarray, Coord, Coord]:
    """Validate maze and endpoints for a search; return (grid, start, end)."""
    grid = validate_maze_array(maze_matrix)
    start = parse_point(start_point, grid.shape, "start_point")
    end = parse_point(end_point, grid.shape, "end_point")
    if grid[start] != 0:
        raise ValueError(f"start_point {list(start)} is a wall cell")
    if grid[end] != 0:
        raise ValueError(f"end_point {list(end)} is a wall cell")
    return grid, start, end


def neighbors_of(grid: np.ndarray, node: Coord) -> Iterator[Coord]:
    """Yield the open 4-connected neighbours of ``node`` in a fixed order."""
    rows, cols = grid.shape
    r, c = node
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc] == 0:
            yield (nr, nc)


def reconstruct_path(parent: Dict[Coord, Optional[Coord]], end: Coord) -> List[List[int]]:
    """Rebuild the path from start to ``end`` using parent pointers."""
    path: List[List[int]] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path


def build_result(algorithm: str, found: bool, parent: Dict[Coord, Optional[Coord]],
                 end: Coord, explored: int, elapsed: float) -> Dict[str, Any]:
    """Assemble the standard solver result dictionary."""
    path = reconstruct_path(parent, end) if found else []
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": (len(path) - 1) if found else -1,
        "search_time": float(elapsed),
        "error": None,
    }


def bfs_distances(grid: np.ndarray, start: Coord) -> Dict[Coord, int]:
    """Return the shortest step distance from ``start`` to every reachable open cell."""
    distances: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors_of(grid, node):
            if nb not in distances:
                distances[nb] = distances[node] + 1
                queue.append(nb)
    return distances


def count_open_components(grid: np.ndarray) -> int:
    """Count the 4-connected regions formed by open (0) cells."""
    rows, cols = grid.shape
    seen = np.zeros((rows, cols), dtype=bool)
    components = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r, c] == 0 and not seen[r, c]:
                components += 1
                seen[r, c] = True
                stack: List[Coord] = [(r, c)]
                while stack:
                    node = stack.pop()
                    for nb in neighbors_of(grid, node):
                        if not seen[nb]:
                            seen[nb] = True
                            stack.append(nb)
    return components
