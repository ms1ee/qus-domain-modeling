"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import make_result
from algorithms.dfs_solver import solve_dfs

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
    "a*": solve_astar,
}


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the requested algorithm.

        Args:
            algorithm: ``"dfs"``, ``"bfs"`` or ``"astar"`` (case-insensitive).
            maze_matrix: 2D maze matrix (0 = path, 1 = wall).
            start_point: ``[row, column]`` start coordinate.
            end_point: ``[row, column]`` end coordinate.

        Returns:
            dict: found_solution (bool), path (list of [row, column]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in SOLVERS:
            return make_result(
                str(algorithm),
                [],
                0,
                0.0,
                f"unsupported algorithm {algorithm!r}; choose from "
                f"{', '.join(self.SUPPORTED_ALGORITHMS)}",
            )
        try:
            return SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - keep the program running
            return make_result(name, [], 0, 0.0, f"unexpected error during search: {exc}")
