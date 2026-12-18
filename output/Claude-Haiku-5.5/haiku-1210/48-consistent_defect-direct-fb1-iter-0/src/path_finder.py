"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms._common import normalize_algorithm
from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import ALGORITHM_LABELS, SOLVER_ALGORITHMS

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Dispatch pathfinding requests to the selected algorithm.

    Invalid inputs never raise; they produce a result dict with
    found_solution=False and a descriptive ``error`` message.
    """

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with "dfs", "bfs" or "astar".

        Returns a dict with keys found_solution, path, explored_nodes_count,
        path_length, plus solution_path, search_time, algorithm and error.
        """
        key = normalize_algorithm(algorithm, SOLVER_ALGORITHMS)
        if key is None:
            return self._error_result(
                f"unsupported algorithm {algorithm!r}; expected one of "
                f"{', '.join(SOLVER_ALGORITHMS)}",
                None,
            )
        try:
            result = SOLVERS[key](maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._error_result(str(exc), key)
        result["algorithm"] = key
        result["error"] = None
        return result

    @staticmethod
    def _error_result(message, key):
        return {
            "found_solution": False,
            "path": [],
            "solution_path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": key,
            "algorithm_label": ALGORITHM_LABELS.get(key) if key else None,
            "error": message,
        }
