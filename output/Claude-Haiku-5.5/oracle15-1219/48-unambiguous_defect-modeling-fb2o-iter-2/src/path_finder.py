"""Pathfinding facade: dispatches to DFS, BFS or A* solvers."""
from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from maze_common import normalize_algorithm


class PathFinder:
    """Public entry point for solving mazes."""

    ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self) -> None:
        self.algorithms = list(self.ALGORITHMS)
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    @staticmethod
    def _failure(algorithm: Any, message: str) -> Dict[str, Any]:
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve a maze with the chosen algorithm ("dfs", "bfs", "astar"; "A*" also accepted).

        Returns dict with: found_solution (bool), path (list of [row, col] lists),
        explored_nodes_count (int), path_length (int, number of cells in path),
        search_time (float), algorithm (str), error (None or message).
        Never raises for bad input.
        """
        name = normalize_algorithm(algorithm)
        if name not in self.solvers:
            return self._failure(
                algorithm,
                f"unsupported algorithm {algorithm!r}; choose from {list(self.ALGORITHMS)}",
            )
        try:
            result = self.solvers[name].solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._failure(name, str(exc))
        return {
            "algorithm": name,
            "found_solution": bool(result.found),
            "path": [[int(r), int(c)] for r, c in result.path],
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
            "error": None,
        }
