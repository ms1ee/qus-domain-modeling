"""Pathfinding facade that validates input and dispatches to solver algorithms."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import normalize_algorithm_name
from maze_validator import MazeValidator


class PathFinder:
    """Solves mazes with DFS, BFS, or A*."""

    SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def __init__(self):
        self._validator = MazeValidator()

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze.

        Returns a dict with found_solution, path ([row, col] list), explored_nodes_count,
        path_length (number of nodes), search_time, algorithm and error (None on success).
        """
        name = normalize_algorithm_name(algorithm)
        if name not in self.SOLVERS:
            return self._failure(str(algorithm), f"unsupported solver algorithm {algorithm!r}; expected one of {sorted(self.SOLVERS)}")
        if start_point is None or end_point is None:
            return self._failure(name, "start_point and end_point are required")

        check = self._validator.validate_format(maze_matrix, start_point, end_point)
        if not check["valid"]:
            return self._failure(name, check["message"])

        try:
            result = self.SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # the pathfinder must never crash the caller
            return self._failure(name, f"search failed: {exc}")
        result["algorithm"] = name
        result["error"] = None
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
