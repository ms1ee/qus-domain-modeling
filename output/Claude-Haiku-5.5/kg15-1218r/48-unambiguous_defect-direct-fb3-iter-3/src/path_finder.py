"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.common import normalize_algorithm
from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from config import SOLVING_ALGORITHMS


class PathFinder:
    """Dispatch pathfinding requests to the appropriate algorithm."""

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def supported_algorithms(self):
        """Return the list of supported pathfinding algorithm names."""
        return list(SOLVING_ALGORITHMS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the named algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive).
            maze_matrix: 2D maze array (0 = path, 1 = wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with success, error, found_solution, path, explored_nodes_count,
            path_length (number of nodes in path) and search_time.
        """
        try:
            key = normalize_algorithm(algorithm, SOLVING_ALGORITHMS)
        except ValueError as exc:
            return self._failure(str(algorithm), str(exc))
        try:
            result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(key, str(exc))
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(key, f"unexpected error during search: {exc}")
        result["success"] = True
        result["error"] = None
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }
