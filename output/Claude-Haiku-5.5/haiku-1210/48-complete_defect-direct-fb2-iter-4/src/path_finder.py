"""Pathfinding facade dispatching to DFS, BFS or A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import failure_result
from algorithms.dfs_solver import solve_dfs

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Unified interface for maze pathfinding algorithms."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy.ndarray (or nested list) with 0 passages / 1 walls.
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int, number of cells),
            search_time (float seconds), algorithm (str) and error (str or None).
            Invalid input yields found_solution False and a descriptive error.
        """
        if not isinstance(algorithm, str):
            return failure_result(
                str(algorithm), f"algorithm must be a string, got {type(algorithm).__name__}"
            )
        name = algorithm.strip().lower()
        if name not in SOLVERS:
            return failure_result(
                name,
                f"unsupported algorithm '{algorithm}'; choose from {sorted(SOLVERS)}",
            )
        try:
            return SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return failure_result(name, str(exc))
