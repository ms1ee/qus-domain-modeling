"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from algorithms.grid_utils import (
    PATH_VALUE,
    check_point_in_bounds,
    parse_point,
    to_maze_array,
    validate_binary_matrix,
)


def normalize_algorithm_name(algorithm: Any) -> str:
    """Map user-facing names (DFS, bfs, A*, a_star) to 'dfs', 'bfs' or 'astar'."""
    if not isinstance(algorithm, str):
        raise TypeError("algorithm name must be a string: 'dfs', 'bfs' or 'astar'")
    key = (algorithm.strip().lower().replace("*", "star")
           .replace("-", "").replace("_", "").replace(" ", ""))
    if key not in ("dfs", "bfs", "astar"):
        raise ValueError(f"unsupported pathfinding algorithm '{algorithm}'; choose dfs, bfs or astar")
    return key


class PathFinder:
    """Solves mazes with DFS, BFS or A*.

    solve() returns a dictionary with keys found_solution, path, explored_nodes_count,
    path_length, search_time, visited_order and error. The path runs from end to start,
    and path_length is its number of cells. Invalid input yields found_solution=False
    with an error message.
    """

    SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def __init__(self) -> None:
        self.algorithm_name: str = ""
        self.visit_status: np.ndarray = np.zeros((0, 0), dtype=bool)

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Find a path between start_point and end_point."""
        try:
            name = normalize_algorithm_name(algorithm)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), "")

        try:
            arr = to_maze_array(maze_matrix)
            validate_binary_matrix(arr)
            start: List[int] = parse_point(start_point, "start_point")
            end: List[int] = parse_point(end_point, "end_point")
            check_point_in_bounds(start, arr.shape, "start_point")
            check_point_in_bounds(end, arr.shape, "end_point")
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), name)

        if arr[start[0], start[1]] != PATH_VALUE:
            return self._failure(f"start point {start} is a wall (value 1)", name)
        if arr[end[0], end[1]] != PATH_VALUE:
            return self._failure(f"end point {end} is a wall (value 1)", name)

        try:
            raw = self.SOLVERS[name](arr, start, end)
        except Exception as exc:  # pragma: no cover - defensive
            return self._failure(f"{name} search failed: {exc}", name)

        self.algorithm_name = name
        self.visit_status = raw["visit_status"]
        return {
            "algorithm": name,
            "found_solution": bool(raw["found_solution"]),
            "path": raw["path"],
            "explored_nodes_count": int(raw["explored_nodes_count"]),
            "path_length": int(raw["path_length"]),
            "search_time": float(raw["search_time"]),
            "visited_order": raw["visited_order"],
            "error": None,
        }

    @staticmethod
    def _failure(message: str, name: str) -> Dict[str, Any]:
        return {
            "algorithm": name,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
            "error": message,
        }
