"""Unified pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.grid_utils import prepare_search_inputs

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Solve maze pathfinding problems with a chosen algorithm.

    Attributes:
        maze_matrix: last validated maze matrix.
        start_point: last validated start point (tuple).
        end_point: last validated end point (tuple).
        solvers: mapping from algorithm name to solver instance.
    """

    def __init__(self):
        self.maze_matrix = None
        self.start_point = None
        self.end_point = None
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start to end.

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (None or message).
            If no path exists, found_solution is False and path is empty.
        """
        name = str(algorithm).lower() if algorithm is not None else ""
        if name not in SUPPORTED_ALGORITHMS:
            return self._failure(name, f"unsupported algorithm '{algorithm}'; "
                                       f"choose from {', '.join(SUPPORTED_ALGORITHMS)}")
        try:
            arr, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))

        self.maze_matrix = arr
        self.start_point = start
        self.end_point = end
        result = self.solvers[name].solve(arr, start, end)
        result["algorithm"] = name
        result["error"] = None
        return result

    @staticmethod
    def _failure(name, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": name or None,
            "error": message,
        }
