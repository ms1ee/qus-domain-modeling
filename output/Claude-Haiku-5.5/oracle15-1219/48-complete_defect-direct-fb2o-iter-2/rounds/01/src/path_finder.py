"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from algorithms.grid_utils import make_result

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    def available_algorithms(self):
        """Return the list of supported algorithm names."""
        return list(SOLVERS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive).
            maze_matrix: numpy.ndarray with 0 (open) and 1 (wall).
            start_point, end_point: [row, column] coordinates.

        Returns:
            dict with found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm, error.
        """
        if not isinstance(algorithm, str) or algorithm.strip().lower() not in SOLVERS:
            return make_result(
                str(algorithm), False, [], 0, 0.0,
                f"unsupported algorithm {algorithm!r}; choose one of {list(SOLVERS)}",
            )
        name = algorithm.strip().lower()
        try:
            return SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # safety net: never crash the caller
            return make_result(name, False, [], 0, 0.0, f"internal error: {exc}")
