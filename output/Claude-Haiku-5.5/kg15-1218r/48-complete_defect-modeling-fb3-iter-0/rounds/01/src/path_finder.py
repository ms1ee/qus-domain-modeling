"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from __future__ import annotations

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.common import SearchResult
from config import SUPPORTED_SOLVERS, normalize_algorithm_name


class PathFinder:
    """Dispatch pathfinding requests to the requested algorithm.

    Attributes:
        algorithm_name: name of the last algorithm run successfully.
        last_result: the last SearchResult produced.
    """

    def __init__(self):
        self.algorithm_name = None
        self.last_result: SearchResult | None = None
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (also accepts "A*").
            maze_matrix: 2D matrix of 0 (open) and 1 (wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int, number of steps),
            search_time (float), error (str or None), algorithm (str).
        """
        key = normalize_algorithm_name(algorithm)
        if key not in SUPPORTED_SOLVERS:
            return self._error_result(
                f"unsupported algorithm {algorithm!r}; choose from {list(SUPPORTED_SOLVERS)}",
                key,
            )
        try:
            result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError, RuntimeError) as exc:
            return self._error_result(str(exc), key)

        self.algorithm_name = key
        self.last_result = result
        out = result.to_dict()
        out["error"] = None
        out["algorithm"] = key
        return out

    @staticmethod
    def _error_result(message: str, algorithm) -> dict:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
            "algorithm": algorithm,
        }
