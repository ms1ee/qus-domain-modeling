"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.dfs_solver import DFSSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.astar_solver import AStarSolver
from config import SUPPORTED_SOLVERS, normalize_algorithm_name


class PathFinder:
    """Unified interface for maze pathfinding algorithms."""

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver,
            "bfs": BFSSolver,
            "astar": AStarSolver,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm ("dfs", "bfs" or "astar").

        Returns:
            dict with found_solution (bool), path (list of [row, col] from start to end),
            explored_nodes_count (int), path_length (int, number of steps),
            search_time (float seconds), space_complexity, success and error.
        """
        name = normalize_algorithm_name(algorithm, SUPPORTED_SOLVERS)
        if name is None:
            return {
                "success": False,
                "algorithm": str(algorithm),
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "space_complexity": "",
                "visit_order": [],
                "error": f"unsupported algorithm: {algorithm!r}; choose 'dfs', 'bfs' or 'astar'",
            }
        try:
            solver = self._solvers[name]()
            return solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # keep the caller from crashing on unexpected input
            return {
                "success": False,
                "algorithm": name,
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "space_complexity": "",
                "visit_order": [],
                "error": f"search failed: {exc}",
            }
