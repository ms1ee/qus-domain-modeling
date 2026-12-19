"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import astar_solve
from algorithms.bfs_solver import bfs_solve
from algorithms.common import normalize_algorithm_name
from algorithms.dfs_solver import dfs_solve
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Dispatch pathfinding requests to the selected algorithm."""

    SOLVERS = {"dfs": dfs_solve, "bfs": bfs_solve, "astar": astar_solve}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm ("dfs", "bfs" or "astar").

        Returns a dict with found_solution, path (list of [row, col] from start to end),
        explored_nodes_count, path_length, search_time, visit_order and error
        (None on success, otherwise a descriptive message).
        """
        try:
            key = normalize_algorithm_name(algorithm, SUPPORTED_SOLVERS)
        except ValueError as exc:
            return self._failure(str(algorithm), str(exc))
        try:
            result = self.SOLVERS[key](maze_matrix, start_point, end_point)
        except (ValueError, TypeError, IndexError) as exc:
            return self._failure(key, str(exc))
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return self._failure(key, f"Unexpected error during search: {exc}")
        result["error"] = None
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visit_order": [],
            "error": message,
        }
