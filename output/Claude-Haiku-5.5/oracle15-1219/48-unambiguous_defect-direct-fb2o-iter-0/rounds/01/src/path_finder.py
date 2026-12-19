"""Unified pathfinding interface over DFS, BFS and A* solvers."""

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import ALGORITHM_ALIASES, SOLVER_ALGORITHMS
from maze_validator import coerce_matrix, validate_points


def normalize_solver_name(algorithm):
    """Return canonical solver name ('dfs', 'bfs', 'astar') or None."""
    if not isinstance(algorithm, str):
        return None
    key = algorithm.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    return key if key in SOLVER_ALGORITHMS else None


class PathFinder:
    """Facade that validates inputs and dispatches to a solver."""

    def __init__(self):
        self._solvers = {
            "dfs": solve_dfs,
            "bfs": solve_bfs,
            "astar": solve_astar,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Returns a dict with keys:
            found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm, error
        """
        name = normalize_solver_name(algorithm)
        if name is None:
            return self._failure(
                algorithm,
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        if start_point is None or end_point is None:
            return self._failure(name, "start_point and end_point are required")

        arr, errors = coerce_matrix(maze_matrix)
        if errors:
            return self._failure(name, "invalid maze: " + "; ".join(errors))

        start, end, errors = validate_points(arr, start_point, end_point)
        if errors:
            return self._failure(name, "invalid input: " + "; ".join(errors))

        result = self._solvers[name](arr, start, end)
        return {
            "algorithm": name,
            "found_solution": result["found"],
            "path": result["path"],
            "explored_nodes_count": result["explored_nodes_count"],
            "path_length": result["path_length"],
            "search_time": result["search_time"],
            "error": None,
        }

    @staticmethod
    def _failure(algorithm, message):
        name = algorithm if isinstance(algorithm, str) else str(algorithm)
        return {
            "algorithm": name,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
