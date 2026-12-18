"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import normalize_name
from algorithms.dfs_solver import DFSSolver
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm ("dfs", "bfs" or "astar").

        Returns:
            dict with found_solution, path (end -> start list of [row, col]),
            explored_nodes_count, path_length, search_time, visited_order,
            algorithm, success and error (None when successful).
        """
        result = {
            "success": False,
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
            name = normalize_name(algorithm, SUPPORTED_SOLVERS, "algorithm")
            solver_result = self._solvers[name].solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError, IndexError, KeyError) as exc:
            result["error"] = str(exc)
            return result
        result.update(solver_result)
        result["algorithm"] = name
        result["success"] = True
        return result
