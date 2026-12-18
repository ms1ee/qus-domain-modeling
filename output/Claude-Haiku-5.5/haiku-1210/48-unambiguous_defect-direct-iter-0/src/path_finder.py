"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import build_solver_result
from algorithms.dfs_solver import solve_dfs
from config import SUPPORTED_SOLVERS

_SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Dispatch pathfinding requests to the selected algorithm."""

    def __init__(self):
        self.supported_algorithms = SUPPORTED_SOLVERS

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy.ndarray or nested list (0 = path, 1 = wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys found_solution, path, explored_nodes_count, path_length,
            search_time, success and error.
        """
        if not isinstance(algorithm, str):
            return build_solver_result(False, [], 0, 0.0, "algorithm must be a string")
        name = algorithm.strip().lower()
        if name not in _SOLVERS:
            return build_solver_result(
                False,
                [],
                0,
                0.0,
                f"Unsupported pathfinding algorithm '{algorithm}'; choose from {list(SUPPORTED_SOLVERS)}",
            )
        return _SOLVERS[name](maze_matrix, start_point, end_point)
