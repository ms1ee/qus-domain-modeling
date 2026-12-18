"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from config import ALGORITHM_ALIASES


class PathFinder:
    """Dispatch pathfinding requests to the appropriate algorithm."""

    SOLVERS = {
        "dfs": dfs_solver.solve,
        "bfs": bfs_solver.solve,
        "astar": astar_solver.solve,
    }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm ("dfs", "bfs" or "astar").

        Returns a dict with keys found_solution, path, explored_nodes_count,
        path_length, search_time, visit_order, algorithm and error. On failure,
        found_solution is False and error contains a description.
        """
        if not isinstance(algorithm, str):
            return self._error_result("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
        key = ALGORITHM_ALIASES.get(algorithm.strip().lower())
        if key is None:
            return self._error_result(
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar"
            )
        try:
            result = self.SOLVERS[key](maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return self._error_result(str(exc))
        result["algorithm"] = key
        result["error"] = None
        return result

    @staticmethod
    def _error_result(message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visit_order": [],
            "algorithm": None,
            "error": message,
        }
