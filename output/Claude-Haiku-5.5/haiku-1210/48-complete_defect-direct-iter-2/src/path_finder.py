"""Unified pathfinding facade for DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import make_result
from algorithms.dfs_solver import solve_dfs

SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}


class PathFinder:
    """Dispatch pathfinding requests to the selected algorithm."""

    @staticmethod
    def supported_algorithms():
        """Return the list of supported algorithm names."""
        return list(SOLVERS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive).
            maze_matrix: 2-D array with 0 = open and 1 = wall.
            start_point: [row, col] start coordinates.
            end_point: [row, col] end coordinates.

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int, number of steps),
            search_time (float seconds) and error (None or message).
        """
        if not isinstance(algorithm, str) or algorithm.strip().lower() not in SOLVERS:
            return make_result(
                False, [], 0, 0.0,
                error=f"unsupported algorithm {algorithm!r}; choose from {list(SOLVERS)}",
            )
        solver = SOLVERS[algorithm.strip().lower()]
        try:
            return solver(maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return make_result(False, [], 0, 0.0, error=f"unexpected error: {exc}")
