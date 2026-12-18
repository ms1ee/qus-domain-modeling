"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from config import SOLVING_ALGORITHMS


def _error_result(message: str, algorithm: Optional[str] = None) -> Dict[str, Any]:
    return {
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "algorithm": algorithm,
        "error": message,
    }


class PathFinder:
    """Dispatch pathfinding requests to the DFS, BFS or A* implementation."""

    SUPPORTED_ALGORITHMS = SOLVING_ALGORITHMS

    def __init__(self) -> None:
        self.algorithm_name: Optional[str] = None
        self.visited_matrix: Optional[np.ndarray] = None
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve a maze with the chosen algorithm.

        Returns a dict with keys: found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm and error (None on success).
        """
        if not isinstance(algorithm, str) or algorithm.lower() not in self.SUPPORTED_ALGORITHMS:
            return _error_result(
                f"unsupported algorithm {algorithm!r}; supported: {', '.join(self.SUPPORTED_ALGORITHMS)}"
            )
        name = algorithm.lower()
        solver = self._solvers[name]
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return _error_result(str(exc), name)
        self.algorithm_name = name
        self.visited_matrix = solver.visited_matrix
        result["algorithm"] = name
        result["error"] = None
        return result
