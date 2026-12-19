"""Shared helpers for maze generation, solving and validation."""

from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from config import DIRECTIONS, PATH

Cell = Tuple[int, int]


def parse_point(point: Any, name: str = "point") -> Cell:
    """Convert a [row, col] coordinate into a tuple of Python ints.

    Raises:
        TypeError: If the point is not a length-2 sequence of integers.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a list, tuple or ndarray of the form [row, col]")
    coords = []
    for value in point:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {type(value).__name__}")
        coords.append(int(value))
    return coords[0], coords[1]


def check_maze_matrix(maze_matrix: Any) -> Optional[str]:
    """Return an error message if the matrix is not a valid maze, else None.

    Valid mazes are non-empty 2D numpy arrays with a numeric (integer, float or
    boolean) dtype whose values are all in the range {0, 1}.
    """
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
    dtype = maze_matrix.dtype
    if not (np.issubdtype(dtype, np.integer) or np.issubdtype(dtype, np.floating)
            or np.issubdtype(dtype, np.bool_)):
        return f"maze_matrix must contain numeric values, got dtype {dtype}"
    if np.issubdtype(dtype, np.floating) and not np.isfinite(maze_matrix).all():
        return "maze_matrix contains non-finite values (NaN or infinity); values must be 0 or 1"
    values = maze_matrix.astype(np.float64) if np.issubdtype(dtype, np.bool_) else maze_matrix
    if not np.isin(values, (0, 1)).all():
        bad = np.unique(values[~np.isin(values, (0, 1))])
        shown = ", ".join(str(v) for v in bad[:5])
        return (f"maze_matrix values out of range: values must be only 0 (path) or 1 (wall); "
                f"found {shown}")
    return None


def validate_point(maze_matrix: np.ndarray, point: Any, name: str,
                   require_open: bool = True) -> Tuple[Optional[Cell], Optional[str]]:
    """Validate a coordinate against a maze. Returns (cell, error)."""
    try:
        cell = parse_point(point, name)
    except TypeError as exc:
        return None, str(exc)
    rows, cols = maze_matrix.shape
    r, c = cell
    if not (0 <= r < rows and 0 <= c < cols):
        return None, f"{name} {list(cell)} is out of bounds for maze of shape {rows}x{cols}"
    if require_open and maze_matrix[r, c] != PATH:
        return None, f"{name} {list(cell)} is a wall, not a path cell"
    return cell, None


def validate_query(maze_matrix: Any, start_point: Any, end_point: Any
                   ) -> Tuple[Optional[Cell], Optional[Cell], Optional[str]]:
    """Validate maze, start and end. Returns (start, end, error)."""
    error = check_maze_matrix(maze_matrix)
    if error:
        return None, None, error
    start, error = validate_point(maze_matrix, start_point, "start_point")
    if error:
        return None, None, error
    end, error = validate_point(maze_matrix, end_point, "end_point")
    if error:
        return None, None, error
    return start, end, None


def make_result(found: bool, path_cells: List[Cell], explored: int,
                elapsed: float, error: Optional[str] = None) -> Dict[str, Any]:
    """Build the standard solver result dictionary."""
    path = [[int(r), int(c)] for r, c in path_cells]
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": error,
    }


def reconstruct_path(parent: Dict[Cell, Optional[Cell]], end: Cell) -> List[Cell]:
    """Rebuild the start-to-end path by following parent links."""
    path: List[Cell] = []
    node: Optional[Cell] = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def open_neighbors(open_mask: np.ndarray, cell: Cell) -> List[Cell]:
    """Return the in-bounds, open 4-neighbours of a cell."""
    r, c = cell
    rows, cols = open_mask.shape
    result: List[Cell] = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
            result.append((nr, nc))
    return result


def flood_fill(open_mask: np.ndarray, start: Cell) -> Set[Cell]:
    """Return the set of open cells reachable from start."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in open_neighbors(open_mask, node):
            if nb not in seen:
                seen.add(nb)
                queue.append(nb)
    return seen


def count_regions(open_mask: np.ndarray) -> int:
    """Count the number of separate connected open regions."""
    rows, cols = open_mask.shape
    seen = np.zeros(open_mask.shape, dtype=bool)
    regions = 0
    for r in range(rows):
        for c in range(cols):
            if open_mask[r, c] and not seen[r, c]:
                regions += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    node = queue.popleft()
                    for nb in open_neighbors(open_mask, node):
                        if not seen[nb]:
                            seen[nb] = True
                            queue.append(nb)
    return regions


def farthest_cell(maze_matrix: np.ndarray, start: Cell) -> Cell:
    """Return the open cell with the greatest BFS distance from start."""
    open_mask = np.asarray(maze_matrix) == PATH
    dist = {start: 0}
    queue = deque([start])
    last = start
    while queue:
        node = queue.popleft()
        last = node
        for nb in open_neighbors(open_mask, node):
            if nb not in dist:
                dist[nb] = dist[node] + 1
                queue.append(nb)
    return last


def cell_grid_shape(rows: int, cols: int) -> Cell:
    """Number of logical cells along each axis; cells sit at even indices."""
    return (rows + 1) // 2, (cols + 1) // 2
