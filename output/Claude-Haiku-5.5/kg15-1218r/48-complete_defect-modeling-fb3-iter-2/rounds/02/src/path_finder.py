"""Unified pathfinding entry point dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.search_utils import make_result


class PathFinder:
    """Selects and runs a pathfinding algorithm on a maze."""

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.name = "PathFinder"
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm.

        algorithm: "dfs", "bfs" or "astar".
        Returns a dict with keys: found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm, error.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.solvers:
            return make_result(
                str(algorithm), False, [], 0, 0.0,
                f"Unsupported algorithm {algorithm!r}; use one of {self.SUPPORTED_ALGORITHMS}",
            )
        return self.solvers[key].solve(maze_matrix, start_point, end_point)
