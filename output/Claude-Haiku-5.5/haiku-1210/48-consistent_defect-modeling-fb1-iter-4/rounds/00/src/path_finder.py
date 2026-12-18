"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to the requested algorithm."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self, heuristic: str = "manhattan") -> None:
        self.heuristic = heuristic

    @staticmethod
    def normalize_name(name: Any) -> str:
        """Normalize names such as 'A*', 'a_star' or ' DFS ' to 'astar'/'dfs'."""
        if not isinstance(name, str):
            return str(name)
        return name.strip().lower().replace("*", "star").replace("_", "").replace("-", "")

    @staticmethod
    def _error_result(name: str, message: str) -> Dict[str, Any]:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visit_order": [],
            "algorithm": name,
            "error": message,
        }

    def solve(
        self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any
    ) -> Dict[str, Any]:
        """Solve a maze with 'dfs', 'bfs' or 'astar'.

        Path is ordered from end_point back to start_point. Returns a dict with
        found_solution, path, explored_nodes_count, path_length and error.
        """
        name = self.normalize_name(algorithm)
        if name not in self.SOLVERS:
            return self._error_result(
                name, f"unsupported algorithm '{algorithm}'; choose from dfs, bfs, astar"
            )
        try:
            if name == "astar":
                solver = AStarSolver(self.heuristic)
            else:
                solver = self.SOLVERS[name]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - keep API non-crashing
            return self._error_result(name, f"search failed: {exc}")

        if result.error:
            return self._error_result(name, result.error)

        return {
            "found_solution": bool(result.found),
            "path": result.path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
            "visit_order": result.visit_order,
            "algorithm": name,
            "error": None,
        }
