"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from utils.grid_utils import build_search_result

SOLVERS = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}
ALGORITHM_NAMES = tuple(SOLVERS.keys())


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    def __init__(self):
        self.name = "PathFinder"

    @staticmethod
    def available_algorithms():
        """Return the supported algorithm names."""
        return list(ALGORITHM_NAMES)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D numeric matrix, 0 = path, 1 = wall.
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict: found_solution, path, explored_nodes_count, path_length,
                  search_time, algorithm, error.
        """
        if not isinstance(algorithm, str) or algorithm.lower() not in SOLVERS:
            result = build_search_result(
                False, [], 0, 0.0,
                f"unknown algorithm {algorithm!r}; choose from {list(ALGORITHM_NAMES)}",
            )
            result["algorithm"] = algorithm if isinstance(algorithm, str) else None
            return result
        key = algorithm.lower()
        try:
            result = SOLVERS[key]().solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            result = build_search_result(False, [], 0, 0.0, f"solver failure: {exc}")
        result["algorithm"] = key
        return result
