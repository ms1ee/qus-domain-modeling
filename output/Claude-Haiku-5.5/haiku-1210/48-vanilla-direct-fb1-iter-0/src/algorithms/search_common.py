"""Helpers shared by the pathfinding algorithm modules."""

from typing import Any, Dict, List, Tuple

from config import PATH
from utils.grid import check_matrix, normalize_point


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any) -> Tuple[Tuple[int, int], Tuple[int, int]]:
    """Validate matrix and endpoints; return start and end as (row, col) tuples."""
    error = check_matrix(maze_matrix)
    if error:
        raise ValueError(error)
    shape = maze_matrix.shape
    start = normalize_point(start_point, shape, "start_point")
    end = normalize_point(end_point, shape, "end_point")
    if maze_matrix[start[0], start[1]] != PATH:
        raise ValueError(f"start point {start} is a wall")
    if maze_matrix[end[0], end[1]] != PATH:
        raise ValueError(f"end point {end} is a wall")
    return (start[0], start[1]), (end[0], end[1])


def make_search_result(path: List[List[int]], explored: int, elapsed: float) -> Dict[str, Any]:
    """Standard solver output dictionary."""
    return {
        "found_solution": bool(path),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": None,
    }
