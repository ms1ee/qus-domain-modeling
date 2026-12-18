"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import normalize_algorithm_name
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm.

    Every coordinate is [row, column]. Paths are lists of [row, column]
    coordinates from start to end. path_length is the number of coordinates
    in the path (0 when no path exists).
    """

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.algorithm_name = None
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (also accepts "a*").
            maze_matrix: numpy.ndarray of 0 (path) and 1 (wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict with keys: success, error, found_solution, path,
            explored_nodes_count, path_length, search_time, algorithm.
        """
        try:
            name = normalize_algorithm_name(algorithm, self.SUPPORTED_ALGORITHMS)
        except (TypeError, ValueError) as exc:
            return self._error_result(algorithm, str(exc))

        solver = self.SOLVERS[name]()
        self.algorithm_name = name
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_result(name, str(exc))

        result["success"] = True
        result["error"] = None
        self.last_result = result
        return result

    @staticmethod
    def _error_result(algorithm, message):
        return {
            "success": False,
            "error": message,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
        }
