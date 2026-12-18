"""Unified pathfinding facade over the DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests and returns uniform result dictionaries."""

    SUPPORTED = ("dfs", "bfs", "astar")

    def __init__(self) -> None:
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Run the named algorithm.

        Returns a dict with keys found_solution, path (start -> end list of
        [row, col]), explored_nodes_count, path_length, search_time,
        visited_order and error. Invalid input yields found_solution=False
        with an error message instead of raising.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.solvers:
            return self._failure(
                str(algorithm),
                f"unsupported algorithm {algorithm!r}; choose one of {', '.join(self.SUPPORTED)}",
            )
        try:
            result = self.solvers[key].solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(key, str(exc))
        result["algorithm"] = key
        if not result["found_solution"]:
            result["error"] = "No path exists between start_point and end_point"
        return result

    @staticmethod
    def _failure(algorithm: str, message: str) -> Dict[str, Any]:
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
            "error": message,
        }
