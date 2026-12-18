"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict, Optional

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to the selected solver.

    Path convention: coordinate lists ordered from the end point to the
    start point, with [row, column] entries. Path length is the number of
    coordinates in the path.
    """

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
    ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}

    def __init__(self) -> None:
        self.name = "PathFinder"
        self.selected_algorithm: Optional[str] = None

    def solve(self, algorithm: str, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Solve the maze with ``algorithm`` ("dfs", "bfs" or "astar").

        Returns:
            dict with keys found_solution (bool), path, explored_nodes_count,
            path_length, search_time, visited_order, frontier_peak, algorithm, error.
        """
        key = self._normalize(algorithm)
        self.selected_algorithm = key
        if key is None:
            return self._failure(
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar", None
            )

        solver = self.SOLVERS[key]()
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # the facade must never crash on bad input
            return self._failure(str(exc), key)

        return {
            "algorithm": key,
            "found_solution": bool(result.found),
            "path": result.path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
            "visited_order": result.visited_order,
            "frontier_peak": int(result.frontier_peak),
            "error": None,
        }

    def _normalize(self, algorithm) -> Optional[str]:
        if not isinstance(algorithm, str):
            return None
        key = algorithm.strip().lower()
        key = self.ALIASES.get(key, key)
        return key if key in self.SOLVERS else None

    @staticmethod
    def _failure(message: str, algorithm: Optional[str]) -> Dict[str, Any]:
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
            "frontier_peak": 0,
            "error": message,
        }
