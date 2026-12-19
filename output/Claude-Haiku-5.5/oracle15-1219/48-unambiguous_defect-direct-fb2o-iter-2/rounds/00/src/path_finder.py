"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import astar_solve
from algorithms.bfs_solver import bfs_solve
from algorithms.common import solver_result
from algorithms.dfs_solver import dfs_solve

_SOLVERS = {
    "dfs": dfs_solve,
    "bfs": bfs_solve,
    "astar": astar_solve,
}


class PathFinder:
    """Facade over the maze pathfinding algorithms."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the requested algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy array or list (0 path, 1 wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with keys: success, algorithm, found_solution (bool), path
            (list of [row, col]), explored_nodes_count, path_length, search_time,
            error (None or message).
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in _SOLVERS:
            return solver_result(
                str(algorithm),
                error=f"unknown pathfinding algorithm {algorithm!r}; "
                      f"expected one of {tuple(_SOLVERS)}",
            )
        try:
            return _SOLVERS[key](maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return solver_result(key, error=f"unexpected solver error: {exc}")
