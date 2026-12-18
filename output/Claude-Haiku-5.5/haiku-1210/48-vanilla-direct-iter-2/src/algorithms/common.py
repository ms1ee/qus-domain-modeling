"""Shared helpers: input validation, grid utilities, layout and path reconstruction.

Coordinate convention: every point is a ``[row, column]`` pair. Maze matrices
are 2-D ``numpy.ndarray`` objects with dtype ``uint8``: 0 marks a path cell and
1 marks a wall.

Maze layout used by the generators: cells sit on even row/column indices and
passages between neighbouring cells sit on the odd indices in between.
Because cells are at even indices, the default start point [0, 0] is always a
cell.
"""

from collections import deque
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
Point = Tuple[int, int]


def to_point(point, name: str = "point") -> Point:
    """Convert a coordinate pair (list, tuple or ndarray) into an ``(int, int)`` tuple."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a coordinate pair [row, col], got {point!r}")
    row, col = point
    for value in (row, col):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {point!r}")
    return int(row), int(col)


def check_maze(maze_matrix) -> None:
    """Raise TypeError/ValueError with a clear message if the maze is malformed."""
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}")
    if not (np.issubdtype(maze_matrix.dtype, np.number) or maze_matrix.dtype == np.bool_):
        raise TypeError(f"maze_matrix must contain numeric values, got dtype {maze_matrix.dtype}")
    if not np.isin(maze_matrix, (0, 1)).all():
        raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")


def check_point(maze: np.ndarray, point, name: str = "point") -> Point:
    """Validate that a point is inside the maze and sits on a path cell."""
    row, col = to_point(point, name)
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {(rows, cols)}"
        )
    if maze[row, col] != 0:
        raise ValueError(f"{name} {[row, col]} is a wall, not a path cell")
    return row, col


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and both endpoints; return ``(maze, start, end)``."""
    check_maze(maze_matrix)
    maze = np.asarray(maze_matrix)
    start = check_point(maze, start_point, "start_point")
    end = check_point(maze, end_point, "end_point")
    return maze, start, end


def open_grid_of(maze: np.ndarray) -> List[List[bool]]:
    """Return a Python list-of-lists of booleans, True where the cell is a path."""
    return (np.asarray(maze) == 0).tolist()


def open_neighbors(open_grid: List[List[bool]], node: Point):
    """Yield in-bounds 4-neighbours of ``node`` that are open paths."""
    row, col = node
    rows = len(open_grid)
    cols = len(open_grid[0])
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and open_grid[n_row][n_col]:
            yield (n_row, n_col)


def reconstruct_path(parent: Dict[Point, Optional[Point]], end: Point) -> List[List[int]]:
    """Rebuild the start-to-end path from a parent map as ``[row, col]`` lists."""
    path: List[List[int]] = []
    node: Optional[Point] = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parent[node]
    path.reverse()
    return path


def build_search_result(found: bool, path: List[List[int]], explored: int, elapsed: float) -> dict:
    """Assemble the standard solver result dictionary.

    ``path_length`` is the number of coordinates in the path (start and end
    included); it is 0 when no path was found.
    """
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def reachable_nodes(maze: np.ndarray, start: Point) -> set:
    """Return the set of open cells reachable from ``start``."""
    open_grid = open_grid_of(maze)
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(open_grid, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def count_open_components(maze: np.ndarray) -> int:
    """Count separate connected regions of open (0) cells."""
    open_grid = open_grid_of(maze)
    rows = len(open_grid)
    cols = len(open_grid[0]) if rows else 0
    seen = [[False] * cols for _ in range(rows)]
    components = 0
    for r in range(rows):
        for c in range(cols):
            if open_grid[r][c] and not seen[r][c]:
                components += 1
                seen[r][c] = True
                stack = [(r, c)]
                while stack:
                    node = stack.pop()
                    for nb in open_neighbors(open_grid, node):
                        if not seen[nb[0]][nb[1]]:
                            seen[nb[0]][nb[1]] = True
                            stack.append(nb)
    return components


def cell_grid_dims(rows: int, cols: int) -> Tuple[int, int]:
    """Number of logical maze cells along each axis for a matrix of the given shape."""
    return (rows + 1) // 2, (cols + 1) // 2


def snap_to_cell(rows: int, cols: int, point, name: str = "start_point") -> Point:
    """Map a matrix coordinate to the logical cell index that contains it.

    Raises ValueError if the coordinate is out of bounds.
    """
    row, col = to_point(point, name)
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {(rows, cols)}"
        )
    n_rows, n_cols = cell_grid_dims(rows, cols)
    return min(row // 2, n_rows - 1), min(col // 2, n_cols - 1)
