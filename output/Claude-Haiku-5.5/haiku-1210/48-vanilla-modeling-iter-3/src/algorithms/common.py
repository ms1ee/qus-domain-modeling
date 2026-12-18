"""Shared helpers for maze generation, solving and validation."""

import time  # noqa: F401  (kept for consumers that time searches)
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

# Four-connected moves: up, down, left, right.
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class PathResult:
    """Result returned by every pathfinding solver."""

    found: bool = False
    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert the result to a plain dictionary."""
        return {
            "found_solution": bool(self.found),
            "path": [list(p) for p in self.path],
            "explored_nodes_count": int(self.nodes_explored),
            "path_length": int(self.path_length),
            "search_time": float(self.search_time),
            "error": self.error,
        }


def validate_size(size: Any) -> Tuple[int, int]:
    """Normalise a maze size argument into (rows, cols).

    Raises TypeError for wrong types and ValueError for invalid values.
    """
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif (
        isinstance(size, (list, tuple))
        and len(size) == 2
        and all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in size)
    ):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if rows < 0 or cols < 0:
        raise ValueError(f"maze size must not be negative, got {size}")
    if rows < 3 or cols < 3:
        raise ValueError("maze size must be at least 3 in each dimension")
    return rows, cols


def validate_point(point: Any, rows: int, cols: int, name: str = "point") -> Tuple[int, int]:
    """Validate a [row, column] coordinate against matrix bounds."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a [row, column] pair")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers")
        values.append(int(value))
    r, c = values
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} {[r, c]} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return r, c


def snap_to_node(row: int, col: int) -> Tuple[int, int]:
    """Snap a coordinate to the passage-node lattice (even row and column)."""
    return row - row % 2, col - col % 2


def end_node(rows: int, cols: int) -> Tuple[int, int]:
    """Return the bottom-right passage node used as the default end point."""
    return ((rows - 1) // 2) * 2, ((cols - 1) // 2) * 2


def check_maze_array(maze_matrix: Any) -> Optional[str]:
    """Return an error message if the matrix is not a usable maze, else None."""
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"
    dtype = maze_matrix.dtype
    if not (np.issubdtype(dtype, np.integer) or dtype == np.bool_):
        return f"maze_matrix must have an integer data type, got {dtype}"
    if not np.isin(maze_matrix, (0, 1)).all():
        return "maze_matrix contains values other than 0 (path) and 1 (wall)"
    return None


def prepare_search(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[np.ndarray, Tuple[int, int], Tuple[int, int]]:
    """Validate solver inputs. Returns (open_grid, start, end).

    Raises TypeError or ValueError with a descriptive message.
    """
    message = check_maze_array(maze_matrix)
    if message is not None:
        raise ValueError(message)
    rows, cols = maze_matrix.shape
    start = validate_point(start_point, rows, cols, "start_point")
    end = validate_point(end_point, rows, cols, "end_point")
    open_grid = np.asarray(maze_matrix) == 0
    if not open_grid[start]:
        raise ValueError("start_point lies on a wall")
    if not open_grid[end]:
        raise ValueError("end_point lies on a wall")
    return open_grid, start, end


def open_neighbors(open_grid: np.ndarray, cell: Tuple[int, int]) -> List[Tuple[int, int]]:
    """Return the four-connected open neighbours of a cell."""
    r, c = cell
    rows, cols = open_grid.shape
    result: List[Tuple[int, int]] = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_grid[nr, nc]:
            result.append((nr, nc))
    return result


def reconstruct_path(parent: Dict[Tuple[int, int], Any], end: Tuple[int, int]) -> List[List[int]]:
    """Rebuild a [row, column] path from a parent map, ordered start -> end."""
    path: List[List[int]] = []
    node: Optional[Tuple[int, int]] = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path


def flood_fill(
    open_grid: np.ndarray,
    start: Tuple[int, int],
    visited: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Breadth-first flood fill over open cells; returns the visited mask."""
    rows, cols = open_grid.shape
    if visited is None:
        visited = np.zeros((rows, cols), dtype=bool)
    visited[start] = True
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        for nb in open_neighbors(open_grid, cell):
            if not visited[nb]:
                visited[nb] = True
                queue.append(nb)
    return visited


def count_components(maze_matrix: np.ndarray) -> int:
    """Count the number of connected regions formed by open (0) cells."""
    open_grid = np.asarray(maze_matrix) == 0
    rows, cols = open_grid.shape
    visited = np.zeros((rows, cols), dtype=bool)
    count = 0
    for r in range(rows):
        for c in range(cols):
            if open_grid[r, c] and not visited[r, c]:
                count += 1
                flood_fill(open_grid, (r, c), visited)
    return count
