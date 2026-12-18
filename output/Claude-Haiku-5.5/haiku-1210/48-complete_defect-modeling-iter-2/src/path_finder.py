"""Unified pathfinding facade over DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.search_utils import failure_result


class PathFinder:
    """Dispatches pathfinding requests to the appropriate solver.

    Coordinates are [row, column]; path entries are [row, column] lists.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy.ndarray with 0 = open, 1 = wall.
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.solvers:
            return failure_result(
                str(algorithm),
                f"Unsupported pathfinding algorithm {algorithm!r}; choose from "
                f"{list(self.SUPPORTED_ALGORITHMS)}.",
            )
        return self.solvers[key].solve(maze_matrix, start_point, end_point)
