"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Dict, Type

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.grid_utils import normalize_point, validate_maze_matrix

ALGORITHM_ALIASES: Dict[str, str] = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

SOLVERS: Dict[str, Type] = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}


def normalize_algorithm(algorithm) -> str:
    """Map a user supplied algorithm name to 'dfs', 'bfs' or 'astar'."""
    if not isinstance(algorithm, str):
        raise TypeError("algorithm name must be a string such as 'dfs', 'bfs' or 'astar'")
    key = algorithm.strip().lower()
    if key not in ALGORITHM_ALIASES:
        raise ValueError(
            f"unsupported pathfinding algorithm '{algorithm}'; choose 'dfs', 'bfs' or 'astar'"
        )
    return ALGORITHM_ALIASES[key]


class PathFinder:
    """Runs a named pathfinding algorithm and returns a plain dictionary result.

    Result keys: found_solution, path (end -> start), explored_nodes_count,
    path_length (number of steps), search_time (seconds), visited_order,
    algorithm and error (None when the call succeeded).
    """

    def __init__(self) -> None:
        self.last_result: Dict = {}

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        result = {
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
            "error": None,
        }
        try:
            name = normalize_algorithm(algorithm)
            result["algorithm"] = name
            maze = validate_maze_matrix(maze_matrix)
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
            solver = SOLVERS[name](start, end)
            result.update(solver.solve(maze).to_dict())
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        self.last_result = result
        return result
