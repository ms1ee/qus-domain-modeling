"""Unified pathfinding interface dispatching to the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Runs a named pathfinding algorithm and returns a plain dict result.

    Invalid inputs never raise: the result has found_solution=False and a
    non-empty ``error`` message.
    """

    def __init__(self):
        self.name = ""
        self.start_point = None
        self.end_point = None
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with "dfs", "bfs" or "astar".

        Returns dict keys: found_solution, path (end -> start), explored_nodes_count,
        path_length, search_time, visited_order, algorithm, error.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else ""
        if key not in self._solvers:
            return self._error_result(
                "Unsupported algorithm %r; choose from %s" % (algorithm, list(SUPPORTED_SOLVERS)),
                key or str(algorithm),
            )
        try:
            result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc), key)

        self.name = key
        if result.path:
            self.start_point = list(result.path[-1])
            self.end_point = list(result.path[0])
        else:
            self.start_point = None
            self.end_point = None
        return {
            "algorithm": key,
            "found_solution": result.found,
            "path": result.path,
            "explored_nodes_count": result.nodes_explored,
            "path_length": result.path_length,
            "search_time": result.search_time,
            "visited_order": result.visited_order,
            "error": "",
        }

    @staticmethod
    def _error_result(message, algorithm):
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
            "error": message,
        }
