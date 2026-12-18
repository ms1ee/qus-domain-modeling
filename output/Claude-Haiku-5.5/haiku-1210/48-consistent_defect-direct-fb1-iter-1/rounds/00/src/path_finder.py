"""Pathfinding facade that dispatches requests to the DFS, BFS and A* solvers."""

from typing import Any, Callable, Dict, Tuple

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import normalize_algorithm
from algorithms.dfs_solver import solve_dfs
from config import SOLVER_ALGORITHMS


class PathFinder:
    """Solve mazes with a selected pathfinding algorithm."""

    def __init__(self):
        """Register the available solvers."""
        self._solvers: Dict[str, Callable[..., dict]] = {
            "dfs": solve_dfs,
            "bfs": solve_bfs,
            "astar": solve_astar,
        }

    @property
    def supported_algorithms(self) -> Tuple[str, ...]:
        """Names of the supported pathfinding algorithms."""
        return tuple(self._solvers.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Find a path from start to end.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D matrix with 0 (path) and 1 (wall).
            start_point: [row, column] start.
            end_point: [row, column] end.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, visited_order, algorithm and error (None on success).
        """
        try:
            name = normalize_algorithm(algorithm, SOLVER_ALGORITHMS)
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc), None)
        try:
            result = self._solvers[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc), name)
        result["algorithm"] = name
        return result

    @staticmethod
    def _error_result(message: str, algorithm) -> Dict[str, Any]:
        """Build a failure result carrying an error description."""
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
            "algorithm": algorithm,
            "error": message,
        }
