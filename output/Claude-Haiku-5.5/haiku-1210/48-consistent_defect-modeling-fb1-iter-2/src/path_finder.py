"""Unified pathfinding facade.

Dispatches to the DFS, BFS or A* solver and returns a uniform result
dictionary with ``found_solution``, ``path``, ``explored_nodes_count`` and
``path_length`` plus timing information. Paths are ordered from end to start.
"""

from __future__ import annotations

from typing import Any, Callable, Dict

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import check_endpoints, validate_matrix

SOLVERS: Dict[str, Callable[..., Dict[str, Any]]] = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}

HEURISTICS: Dict[str, str] = {
    "dfs": "none",
    "bfs": "none",
    "astar": "manhattan",
}


class PathFinder:
    """Solve mazes with DFS, BFS or A*."""

    def __init__(self) -> None:
        self.algorithm = None
        self.heuristic = None
        self.visited_matrix = None
        self.last_result = None

    def solve(
        self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any
    ) -> Dict[str, Any]:
        """Find a path between two points.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D integer matrix with 0 = path and 1 = wall.
            start_point: ``[row, column]`` of the start.
            end_point: ``[row, column]`` of the end.

        Returns:
            dict with keys ``success``, ``found_solution``, ``path`` (list of
            ``[row, column]`` from end to start), ``explored_nodes_count``,
            ``path_length``, ``search_time``, ``visited_order``, ``algorithm``,
            ``heuristic`` and ``error`` (None on success).
        """
        try:
            if not isinstance(algorithm, str):
                raise TypeError("algorithm must be a string")
            algo = algorithm.strip().lower()
            if algo not in SOLVERS:
                raise ValueError(
                    f"unsupported algorithm {algorithm!r}; "
                    "choose from dfs, bfs, astar"
                )
            matrix = validate_matrix(maze_matrix)
            start, end = check_endpoints(matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        raw = SOLVERS[algo](matrix, start, end)
        self.algorithm = algo
        self.heuristic = HEURISTICS[algo]
        self.visited_matrix = raw.pop("visited_matrix")

        result = dict(raw)
        result.update(
            success=True,
            algorithm=algo,
            heuristic=self.heuristic,
            error=None,
        )
        self.last_result = result
        return result

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
            "algorithm": None,
            "heuristic": None,
            "error": message,
        }
