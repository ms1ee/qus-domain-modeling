"""Unified pathfinding facade dispatching to DFS, BFS or A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solves mazes with a selectable algorithm and returns uniform results."""

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
    _SOLVERS = {
        "dfs": DFSSolver,
        "bfs": BFSSolver,
        "astar": AStarSolver,
    }

    def __init__(self):
        self.algorithm_name = None
        self.last_result = None

    def _normalize_algorithm(self, algorithm):
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string")
        name = algorithm.strip().lower()
        if name not in self.SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"unsupported algorithm '{algorithm}'; "
                f"choose from {list(self.SUPPORTED_ALGORITHMS)}")
        return name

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

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze.

        algorithm: "dfs" | "bfs" | "astar".
        Returns a dict with keys found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm and error (None on success).
        """
        try:
            name = self._normalize_algorithm(algorithm)
        except (TypeError, ValueError) as exc:
            return self._failure(None, str(exc))

        try:
            solver = self._SOLVERS[name]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # keep the program alive on bad input
            return self._failure(name, f"search failed: {exc}")

        result["algorithm"] = name
        result["error"] = None
        self.algorithm_name = name
        self.last_result = result
        return result
