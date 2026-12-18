"""Unified pathfinding entry point that dispatches to the solver algorithms."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from common import check_open_point, normalize_point, validate_maze_array


class PathFinder:
    """Solves mazes with DFS, BFS or A*."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.algorithm = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Returns a dict with keys: found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm, success, error.
        Invalid input yields success=False with a descriptive error message.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        self.algorithm = name
        if name not in self.SOLVERS:
            return self._failure(algorithm, f"unsupported algorithm {algorithm!r}; choose 'dfs', 'bfs' or 'astar'")
        try:
            validate_maze_array(maze_matrix)
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
            check_open_point(maze_matrix, start, "start_point")
            check_open_point(maze_matrix, end, "end_point")
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))

        solver = self.SOLVERS[name]()
        return solver.solve(maze_matrix, start, end)

    @staticmethod
    def _failure(algorithm, message):
        return {
            "algorithm": algorithm,
            "success": False,
            "error": message,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }
