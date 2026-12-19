"""Unified pathfinding interface over the DFS, BFS and A* solvers."""
from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import MazeInputError
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatch pathfinding requests to the appropriate solver."""

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.algorithm_name = None
        self._solvers = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two points.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D 0/1 maze (1 = wall, 0 = passage).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict: Keys ``success``, ``error``, ``algorithm``, ``found_solution``
            (bool), ``path`` (list of [row, col]), ``explored_nodes_count``,
            ``path_length`` and ``search_time``. Errors are reported through
            ``success=False`` and ``error`` instead of exceptions.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        try:
            if key not in self.SUPPORTED_ALGORITHMS:
                raise MazeInputError(
                    f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar"
                )
            self.algorithm_name = key
            solver = self._solvers[key]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "algorithm": key,
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
            }
        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "found_solution": result.found,
            "path": result.path,
            "explored_nodes_count": result.nodes_explored,
            "path_length": result.path_length,
            "search_time": result.search_time,
        }
