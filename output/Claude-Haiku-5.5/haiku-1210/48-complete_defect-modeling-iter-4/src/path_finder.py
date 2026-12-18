"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from maze_utils import search_result


class PathFinder:
    """Dispatch path finding requests to a named algorithm."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the requested algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy.ndarray with 0 (open) and 1 (wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with keys found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm and error.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self.SOLVERS:
            return search_result(
                algorithm, False, [], 0, 0.0,
                f"Unknown pathfinding algorithm {algorithm!r}; choose 'dfs', 'bfs' or 'astar'.")
        return self.SOLVERS[name]().solve(maze_matrix, start_point, end_point)
