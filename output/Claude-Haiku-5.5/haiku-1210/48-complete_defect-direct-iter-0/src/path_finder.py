"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import SOLVING_ALGORITHMS
from maze_validator import MazeValidator


class PathFinder:
    """Unified entry point for the pathfinding algorithms."""

    def __init__(self) -> None:
        self._validator = MazeValidator()
        self._solvers = {
            "dfs": solve_dfs,
            "bfs": solve_bfs,
            "astar": solve_astar,
        }

    def solve(
        self,
        algorithm: str,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
    ) -> Dict[str, Any]:
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D matrix with 0 (open) and 1 (wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float)
            and error (str or None). Invalid input yields found_solution False
            and a descriptive error message instead of an exception.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else algorithm
        if name not in self._solvers:
            return self._error_result(
                f"unsupported pathfinding algorithm {algorithm!r}; "
                f"expected one of {', '.join(SOLVING_ALGORITHMS)}"
            )
        if start_point is None or end_point is None:
            return self._error_result("start_point and end_point are required")
        report = self._validator.validate(maze_matrix, start_point, end_point)
        if not report["valid"]:
            return self._error_result(report["message"])
        try:
            return self._solvers[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc))

    @staticmethod
    def _error_result(message: str) -> Dict[str, Any]:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
