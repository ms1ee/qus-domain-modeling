"""Pathfinding facade dispatching to the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import make_result, normalize_algorithm_name
from algorithms.dfs_solver import solve_dfs


class PathFinder:
    """Unified interface for maze pathfinding algorithms."""

    def __init__(self):
        self._solvers = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def available_algorithms(self):
        """Return the supported canonical algorithm names."""
        return list(self._solvers.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the selected algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (aliases such as "a*" are accepted).
            maze_matrix: numpy.ndarray or nested list with 0 (path) and 1 (wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with found_solution, path (list of [row, col]),
            explored_nodes_count, path_length, search_time, error and algorithm.
        """
        name = normalize_algorithm_name(algorithm)
        if name not in self._solvers:
            result = make_result(
                False,
                [],
                0,
                0.0,
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
            result["algorithm"] = str(algorithm)
            return result
        try:
            result = self._solvers[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - facade must never crash
            result = make_result(False, [], 0, 0.0, f"search failed: {exc}")
        result["algorithm"] = name
        return result
