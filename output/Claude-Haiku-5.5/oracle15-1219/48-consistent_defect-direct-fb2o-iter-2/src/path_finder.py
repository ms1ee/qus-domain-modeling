"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from algorithms.grid_utils import normalize_algorithm_name
from config import SUPPORTED_SOLVERS

_SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Unified entry point for maze pathfinding."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D numpy array (0 path, 1 wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, col] from start
            to end, empty if not found), explored_nodes_count, path_length,
            search_time, visited_order, max_frontier_size, algorithm and error
            (None on success, message on failure).
        """
        name = None
        try:
            name = normalize_algorithm_name(algorithm, SUPPORTED_SOLVERS)
            result = _SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))
        result["algorithm"] = name
        return result

    @staticmethod
    def _failure(name, message):
        return {
            "found_solution": False,
            "path": [],
            "visited_order": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "max_frontier_size": 0,
            "algorithm": name,
            "error": message,
        }
