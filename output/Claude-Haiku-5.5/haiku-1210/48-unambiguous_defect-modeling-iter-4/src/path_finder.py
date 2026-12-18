"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to a named algorithm."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.algorithm_name = None
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze with the chosen algorithm ("dfs", "bfs" or "astar").

        Returns:
            dict with keys: algorithm, found_solution (bool), path (list of
            [row, col]), explored_nodes_count (int), path_length (int, steps),
            search_time (float seconds), error (str or None).
        """
        if not isinstance(algorithm, str):
            return self._error("algorithm must be a string")
        name = algorithm.strip().lower()
        if name == "a*":
            name = "astar"
        if name not in self.SOLVERS:
            return self._error(
                f"unsupported algorithm '{algorithm}'; choose from {sorted(self.SOLVERS)}"
            )
        self.algorithm_name = name
        result = self.SOLVERS[name]().solve(maze_matrix, start_point, end_point)
        self.last_result = result
        return {
            "algorithm": name,
            "found_solution": result.found,
            "path": result.path,
            "explored_nodes_count": result.nodes_explored,
            "path_length": result.path_length,
            "search_time": result.search_time,
            "error": result.error,
        }

    @staticmethod
    def _error(message):
        return {
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
