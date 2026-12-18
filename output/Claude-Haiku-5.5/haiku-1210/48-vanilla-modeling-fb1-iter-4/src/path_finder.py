"""Unified pathfinding interface dispatching to DFS, BFS or A* solvers.

Every call returns a dict with keys: found_solution, path, explored_nodes_count,
path_length, search_time, algorithm, error. Invalid input yields found_solution
False and a descriptive `error` message instead of raising.
"""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}


class PathFinder:
    """Front-end for the maze pathfinding algorithms."""

    def __init__(self):
        self.algorithm_name = None
        self.visited_matrix = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in SOLVERS:
            return self._error_result(
                str(algorithm),
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        self.algorithm_name = name
        try:
            return SOLVERS[name]().solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._error_result(name, str(exc))

    @staticmethod
    def _error_result(algorithm, message):
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
