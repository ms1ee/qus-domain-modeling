"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms._common import make_result
from config import normalize_solver_name, SOLVER_ALGORITHMS


class PathFinder:
    """Solves mazes with DFS, BFS or A*."""

    def __init__(self):
        self._solvers = {
            "dfs": dfs_solver.solve,
            "bfs": bfs_solver.solve,
            "astar": astar_solver.solve,
        }

    @staticmethod
    def available_algorithms():
        """Return the list of supported solver names."""
        return list(SOLVER_ALGORITHMS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive, "A*" accepted).
            maze_matrix: uint8 maze matrix (0 path, 1 wall).
            start_point: [row, col] start.
            end_point: [row, col] end.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, error and algorithm.
        """
        key = normalize_solver_name(algorithm)
        if key is None:
            result = make_result(
                False, [], 0, 0.0,
                f"unsupported algorithm {algorithm!r}; choose from {', '.join(SOLVER_ALGORITHMS)}",
            )
            result["algorithm"] = str(algorithm)
            return result
        try:
            result = self._solvers[key](maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            result = make_result(False, [], 0, 0.0, f"search failed: {exc}")
        result["algorithm"] = key
        return result
