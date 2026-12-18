"""Shared helpers for the pathfinding algorithms."""

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from utils.coords import in_bounds, path_to_list, to_point, Point


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any) -> Tuple[np.ndarray, Point, Point]:
    """Validate search inputs.

    Returns:
        (passable, start, end) where passable is a boolean matrix (True = open).

    Raises:
        TypeError / ValueError with a descriptive message on invalid input.
    """
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions")
    is_numeric = (
        np.issubdtype(maze_matrix.dtype, np.integer)
        or np.issubdtype(maze_matrix.dtype, np.floating)
        or maze_matrix.dtype == np.bool_
    )
    if not is_numeric:
        raise TypeError(f"maze_matrix must be numeric, got dtype {maze_matrix.dtype}")
    if not np.isin(maze_matrix, [0, 1]).all():
        raise ValueError("maze values must be 0 (open) or 1 (wall)")

    start = to_point(start_point, "start_point")
    end = to_point(end_point, "end_point")
    shape = maze_matrix.shape
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(point, shape):
            raise ValueError(f"{name} {list(point)} is out of bounds for maze shape {shape}")

    passable = maze_matrix == 0
    if not passable[start]:
        raise ValueError(f"start_point {list(start)} is a wall")
    if not passable[end]:
        raise ValueError(f"end_point {list(end)} is a wall")
    return passable, start, end


def reconstruct_path(parent: Dict[Point, Optional[Point]], end: Point) -> List[Point]:
    """Rebuild the path from start to end using parent pointers."""
    path: List[Point] = []
    node: Optional[Point] = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def make_result(
    algorithm: str,
    found: bool,
    path: Sequence[Point],
    explored: int,
    search_time: float,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """Build the standard solver result dictionary."""
    path_list = path_to_list(path) if found else []
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path_list,
        "path_length": len(path_list),
        "explored_nodes_count": int(explored),
        "search_time": float(search_time),
        "error": error,
    }


def failure_result(algorithm: str, message: str) -> Dict[str, Any]:
    """Build a result dictionary describing a failed search."""
    return make_result(algorithm, False, [], 0, 0.0, message)
