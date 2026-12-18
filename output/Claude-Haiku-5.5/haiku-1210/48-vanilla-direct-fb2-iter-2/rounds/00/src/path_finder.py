"""Unified pathfinding entry point."""

import time

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import make_result
from algorithms.dfs_solver import solve_dfs
from config import SUPPORTED_SOLVERS

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Dispatches pathfinding requests to DFS, BFS or A*."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm ("dfs", "bfs" or "astar").

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count, path_length (number of cells on the path,
            0 when no path), search_time (seconds), algorithm and error
            (None on success, message on failure).
        """
        started = time.perf_counter()
        name = algorithm.lower() if isinstance(algorithm, str) else repr(algorithm)
        try:
            if name not in SOLVERS:
                raise ValueError(
                    f"unsupported pathfinding algorithm {algorithm!r}; "
                    f"choose from {', '.join(SUPPORTED_SOLVERS)}"
                )
            result = SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # the API must never crash on bad input
            result = make_result(False, [], 0, time.perf_counter() - started)
            result["error"] = str(exc)
        result["algorithm"] = name
        return result
