"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import failure_result
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solve mazes with a named algorithm.

    Attributes:
        last_algorithm: name of the last algorithm used.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }
        self.last_algorithm = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between start and end.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D maze matrix (0 path, 1 wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm, error.
        """
        try:
            if not isinstance(algorithm, str):
                return failure_result("algorithm must be a string, one of "
                                      f"{self.SUPPORTED_ALGORITHMS}")
            name = algorithm.strip().lower()
            solver = self._solvers.get(name)
            if solver is None:
                return failure_result(f"unsupported algorithm {algorithm!r}; choose from "
                                      f"{self.SUPPORTED_ALGORITHMS}")
            result = solver.solve(maze_matrix, start_point, end_point)
            result["algorithm"] = name
            self.last_algorithm = name
            return result
        except Exception as exc:  # defensive: never crash the caller
            return failure_result(f"unexpected error while solving: {exc}")
