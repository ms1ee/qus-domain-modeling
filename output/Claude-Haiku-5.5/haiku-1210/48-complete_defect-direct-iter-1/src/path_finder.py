"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import astar_solve
from algorithms.bfs_solver import bfs_solve
from algorithms.common import error_solver_result
from algorithms.dfs_solver import dfs_solve

SOLVER_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
}


class PathFinder:
    """Facade that dispatches pathfinding requests to the solver modules."""

    SOLVERS = {"dfs": dfs_solve, "bfs": bfs_solve, "astar": astar_solve}

    def supported_algorithms(self):
        """Return the list of supported solver names."""
        return list(self.SOLVERS.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the named algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D array with 0 = open, 1 = wall.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm and error (None on success).
        """
        if not isinstance(algorithm, str):
            return error_solver_result(
                str(algorithm),
                f"algorithm must be a string, got {type(algorithm).__name__}",
            )
        key = SOLVER_ALIASES.get(algorithm.strip().lower())
        if key is None:
            return error_solver_result(
                algorithm,
                f"unsupported pathfinding algorithm {algorithm!r}; "
                f"choose from {self.supported_algorithms()}",
            )
        try:
            return self.SOLVERS[key](maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return error_solver_result(key, f"unexpected error during search: {exc}")
