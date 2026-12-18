"""Unified pathfinding facade over DFS, BFS and A* solvers."""

from __future__ import annotations

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Dispatch maze solving requests to the selected algorithm.

    Attributes:
        algorithm_name: name of the most recently used algorithm.
    """

    def __init__(self):
        self.algorithm_name = None
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two points.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: maze matrix (0 path, 1 wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with success, found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm and error (None on success).
        """
        key = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
        self.algorithm_name = key
        if key not in self.solvers:
            return self._error(key, f"unsupported algorithm '{algorithm}'; use one of {SUPPORTED_ALGORITHMS}")
        try:
            result = self.solvers[key].solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._error(key, str(exc))
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return self._error(key, f"unexpected search failure: {exc}")
        result.update({"success": True, "algorithm": key, "error": None})
        return result

    @staticmethod
    def _error(key, message):
        return {
            "success": False,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": key,
            "error": message,
        }
