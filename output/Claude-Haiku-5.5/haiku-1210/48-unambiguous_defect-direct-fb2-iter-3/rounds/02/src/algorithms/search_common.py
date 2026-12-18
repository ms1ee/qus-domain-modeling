"""Shared helpers for the pathfinding algorithm modules."""

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from algorithms.grid_utils import normalize_point
from config import WALL
from maze_validator import MazeValidator

Point = Tuple[int, int]


def prepare_search(maze_matrix, start_point, end_point) -> Tuple[np.ndarray, Point, Point]:
    """Validate inputs for a search and return normalized values.

    Args:
        maze_matrix: Maze matrix (numpy array or nested list).
        start_point: [row, column] start coordinate.
        end_point: [row, column] end coordinate.

    Returns:
        Tuple (maze as uint8 ndarray, start tuple, end tuple).

    Raises:
        ValueError: With a descriptive message if any input is invalid.
    """
    maze, errors = MazeValidator.check_matrix(maze_matrix)
    if errors:
        raise ValueError("; ".join(errors))
    shape = maze.shape
    try:
        start = normalize_point(start_point, shape)
    except ValueError as exc:
        raise ValueError(f"start_point: {exc}") from None
    try:
        end = normalize_point(end_point, shape)
    except ValueError as exc:
        raise ValueError(f"end_point: {exc}") from None
    if int(maze[start[0], start[1]]) == WALL:
        raise ValueError(f"start_point {start} is a wall")
    if int(maze[end[0], end[1]]) == WALL:
        raise ValueError(f"end_point {end} is a wall")
    return maze, (start[0], start[1]), (end[0], end[1])


def build_result(found: bool, path: List[List[int]], explored: int,
                 elapsed: float, error: Any = None) -> Dict[str, Any]:
    """Assemble the standard solver result dictionary."""
    path_length = len(path) - 1 if found and path else 0
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": int(path_length),
        "search_time": float(elapsed),
        "error": error,
    }


def failure_result(message: str, elapsed: float) -> Dict[str, Any]:
    """Build a result for invalid input or unsolvable requests."""
    return build_result(False, [], 0, elapsed, message)


def reconstruct_path(parent: Dict[Point, Any], end: Point) -> List[List[int]]:
    """Rebuild the start-to-end path from a parent mapping."""
    path: List[List[int]] = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path
