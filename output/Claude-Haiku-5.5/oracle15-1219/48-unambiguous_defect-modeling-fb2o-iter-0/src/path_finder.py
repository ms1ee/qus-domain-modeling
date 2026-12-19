"""Pathfinding facade that dispatches to DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solve mazes with a selected algorithm and return a uniform dictionary."""

    name = "PathFinder"
    ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self) -> None:
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve a maze.

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        if not isinstance(algorithm, str) or algorithm.strip().lower() not in self.ALGORITHMS:
            return self._failure(
                str(algorithm),
                f"unsupported algorithm {algorithm!r}; choose from {', '.join(self.ALGORITHMS)}",
            )
        name = algorithm.strip().lower()
        try:
            result = self._solvers[name].solve(maze_matrix, start_point, end_point)
        except Exception as exc:
            return self._failure(name, f"unexpected error while solving: {exc}")
        data = result.to_dict()
        data["algorithm"] = name
        return data

    @staticmethod
    def _failure(algorithm: str, message: str) -> Dict[str, Any]:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
