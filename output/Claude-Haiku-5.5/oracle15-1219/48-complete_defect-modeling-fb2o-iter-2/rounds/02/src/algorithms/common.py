"""Helpers shared by the maze generators and the path solvers."""

from typing import Any, List, Dict, Sequence, Tuple

import numpy as np

from maze_validator import (
    Coord,
    DIRECTIONS,
    MazeValidator,
    parse_point,
)


def cell_to_matrix(cell: Coord) -> Coord:
    """Map a logical maze cell (row, col) to its matrix position."""
    return (2 * cell[0] + 1, 2 * cell[1] + 1)


def wall_between(cell_a: Coord, cell_b: Coord) -> Coord:
    """Return the matrix position of the wall separating two adjacent cells."""
    ma = cell_to_matrix(cell_a)
    mb = cell_to_matrix(cell_b)
    return ((ma[0] + mb[0]) // 2, (ma[1] + mb[1]) // 2)


def cell_neighbors(cell: Coord, size: int) -> List[Coord]:
    """Return logical cell neighbours inside a size x size cell grid."""
    r, c = cell
    result: List[Coord] = []
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < size and 0 <= nc < size:
            result.append((nr, nc))
    return result


def validate_generation_args(size: Any, start_point: Any) -> Tuple[int, Coord]:
    """Validate maze size (in cells) and the starting cell.

    Returns (size, start_cell). Raises TypeError or ValueError on bad input.
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"size must be an integer number of cells, got {size!r}")
    size = int(size)
    if size <= 0:
        raise ValueError(f"size must be a positive integer, got {size}")
    if start_point is None:
        start = (0, 0)
    else:
        start = parse_point(start_point, "start_point")
    if not (0 <= start[0] < size and 0 <= start[1] < size):
        raise ValueError(
            f"start_point {list(start)} is out of bounds for a maze with {size}x{size} cells"
        )
    return size, start


def prepare_search(maze_matrix: Any, start_point: Any,
                   end_point: Any) -> Tuple[np.ndarray, Coord, Coord]:
    """Validate search inputs and return (uint8 maze, start, end).

    Raises ValueError (or TypeError) with a descriptive message on failure.
    """
    validator = MazeValidator()
    maze, errors = validator.check_matrix(maze_matrix)
    if errors:
        raise ValueError("; ".join(errors))
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    point_errors = validator.check_points(maze, start, end)
    if point_errors:
        raise ValueError("; ".join(point_errors))
    return maze, start, end


def reconstruct_path(parent: Dict[Coord, Any], end: Coord) -> List[Coord]:
    """Rebuild the start-to-end path from a parent mapping."""
    path: List[Coord] = []
    node: Any = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def build_result(algorithm: str, path: Sequence[Coord], explored: int,
                 search_time: float, error: Any = None) -> Dict[str, Any]:
    """Build the standard solver result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "algorithm": algorithm,
        "found_solution": bool(path_list) and error is None,
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": len(path_list),
        "search_time": float(search_time),
        "error": error,
    }
