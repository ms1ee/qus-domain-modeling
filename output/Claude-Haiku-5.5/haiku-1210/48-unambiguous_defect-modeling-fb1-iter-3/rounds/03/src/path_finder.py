"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from utils.grid_utils import build_search_result


class PathFinder:
    """Solves mazes with a selected algorithm and returns a uniform result."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self) -> None:
        self.algorithm_name = None
        self.start_point = None
        self.end_point = None

    def solve(
        self,
        algorithm: str,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
    ) -> Dict[str, Any]:
        """Find a path.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm and error (None on success).
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.SOLVERS:
            result = build_search_result(
                False,
                [],
                0,
                0.0,
                error=f"unsupported algorithm {algorithm!r}; expected one of {self.SUPPORTED_ALGORITHMS}",
            )
            result["algorithm"] = name
            return result

        self.algorithm_name = name
        self.start_point = start_point
        self.end_point = end_point
        solver = self.SOLVERS[name]()
        result = solver.solve(maze_matrix, start_point, end_point)
        result["algorithm"] = name
        return result
