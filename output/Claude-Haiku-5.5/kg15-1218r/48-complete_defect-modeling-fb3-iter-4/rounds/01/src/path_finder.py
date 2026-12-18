"""Unified entry point for the DFS, BFS, and A* path-finding algorithms."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from grid_utils import error_result

SOLVERS = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}


class PathFinder:
    """Dispatches path-finding requests to the algorithm modules."""

    def supported_algorithms(self):
        """Return the list of supported algorithm names."""
        return list(SOLVERS.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm ("dfs", "bfs", or "astar").

        Returns a dict with found_solution (bool), path (list of [row, col]),
        explored_nodes_count (int), path_length (int), search_time (float),
        algorithm (str), and error (str, only when the request is invalid).
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in SOLVERS:
            return error_result(
                f"unsupported algorithm {algorithm!r}; choose from {', '.join(SOLVERS)}"
            )
        result = SOLVERS[name]().solve(maze_matrix, start_point, end_point)
        result["algorithm"] = name
        return result
