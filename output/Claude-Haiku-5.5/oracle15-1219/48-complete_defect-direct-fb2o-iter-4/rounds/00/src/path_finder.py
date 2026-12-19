"""Path-finding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import make_result
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Unified interface for the path-finding algorithms."""

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive).
            maze_matrix: 2-D 0/1 maze (0 = open, 1 = wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys algorithm, found_solution (bool), path (list of
            [row, col]), explored_nodes_count (int), path_length (int, number
            of coordinates including start and end), search_time (seconds),
            error (None or message).
        """
        key = str(algorithm).strip().lower()
        solver = self._solvers.get(key)
        if solver is None:
            return make_result(
                key, False, [], 0, 0.0,
                f"unsupported algorithm '{algorithm}'; choose from dfs, bfs, astar",
            )
        return solver.solve(maze_matrix, start_point, end_point)
