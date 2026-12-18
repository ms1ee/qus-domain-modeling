"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import build_search_result, normalize_algorithm_name
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solves mazes with the algorithm named in the call.

    Returned dictionaries contain found_solution, path (end -> start),
    explored_nodes_count, path_length, search_time, visit_order and error.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.algorithm_name = None
        self._solver_classes = {
            "dfs": DFSSolver,
            "bfs": BFSSolver,
            "astar": AStarSolver,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze using the given algorithm ("dfs", "bfs" or "astar")."""
        try:
            name = normalize_algorithm_name(algorithm)
        except TypeError as exc:
            return build_search_result(False, [], 0, 0.0, [], error=str(exc))
        if name not in self.SUPPORTED_ALGORITHMS:
            return build_search_result(
                False,
                [],
                0,
                0.0,
                [],
                error=f"Unsupported pathfinding algorithm '{algorithm}'; choose from {self.SUPPORTED_ALGORITHMS}",
            )
        solver = self._solver_classes[name]()
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return build_search_result(False, [], 0, 0.0, [], error=f"Pathfinding failed: {exc}")
        self.algorithm_name = name
        result["algorithm"] = name
        return result
