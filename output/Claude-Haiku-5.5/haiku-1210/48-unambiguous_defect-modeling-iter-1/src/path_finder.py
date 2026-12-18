"""Facade for running the DFS, BFS and A* pathfinding algorithms."""

from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.base import PathSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}


class PathFinder:
    """Unified entry point for maze solving."""

    def __init__(self) -> None:
        self.last_result: Dict[str, Any] = {}

    @staticmethod
    def supported_algorithms():
        """Return the list of supported algorithm names."""
        return list(SOLVERS.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: uint8 maze (0 path, 1 wall).
            start_point: ``[row, col]`` start.
            end_point: ``[row, col]`` end.

        Returns:
            dict with keys ``found_solution``, ``path``, ``explored_nodes_count``,
            ``path_length``, ``search_time``, ``algorithm`` and ``error``.
            On failure ``error`` contains a description and ``found_solution`` is False.
        """
        response: Dict[str, Any] = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": None,
            "error": None,
        }
        try:
            key = str(algorithm).strip().lower() if algorithm is not None else ""
            if key not in SOLVERS:
                response["error"] = (
                    f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar"
                )
                return response
            response["algorithm"] = key
            solver: PathSolver = SOLVERS[key]()
            result = solver.solve(maze_matrix, start_point, end_point)
            response["found_solution"] = result.found
            response["path"] = result.path
            response["explored_nodes_count"] = result.nodes_explored
            response["path_length"] = result.path_length
            response["search_time"] = result.search_time
            if not result.found:
                response["error"] = "no path exists between start_point and end_point"
        except (ValueError, TypeError) as exc:
            response["error"] = str(exc)
        self.last_result = response
        return response
