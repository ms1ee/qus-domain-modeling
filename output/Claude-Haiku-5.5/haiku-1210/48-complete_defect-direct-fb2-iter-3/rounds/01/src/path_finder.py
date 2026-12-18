"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import parse_point
from algorithms.dfs_solver import DFSSolver
from maze_validator import MazeValidator


class PathFinder:
    """Solve mazes with a named pathfinding algorithm."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self) -> None:
        self._validator = MazeValidator()
        self._solvers = {name: cls() for name, cls in self.SOLVERS.items()}

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any,
              end_point: Any) -> Dict[str, Any]:
        """Find a path between two points.

        Args:
            algorithm: ``"dfs"``, ``"bfs"`` or ``"astar"``.
            maze_matrix: Maze matrix (0 open, 1 wall).
            start_point: Start coordinate [row, column].
            end_point: End coordinate [row, column].

        Returns:
            Dictionary with ``success``, ``error``, ``found_solution`` (bool),
            ``path`` (list of [row, column]; empty if not found),
            ``explored_nodes_count``, ``path_length`` (number of cells in
            the path, 0 if not found), ``search_time`` (seconds) and
            ``algorithm``.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self._solvers:
            return self._failure(
                f"unsupported pathfinding algorithm {algorithm!r}; choose 'dfs', 'bfs' or 'astar'",
                key,
            )

        matrix, errors = self._validator.check_matrix(maze_matrix)
        if errors:
            return self._failure("; ".join(errors), key)

        try:
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), key)

        _, _, point_errors = self._validator.resolve_points(matrix, start, end)
        if point_errors:
            return self._failure("; ".join(point_errors), key)

        try:
            result = self._solvers[key].solve(matrix, start, end)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), key)

        result.update({"success": True, "error": None, "algorithm": key})
        return result

    @staticmethod
    def _failure(message: str, algorithm: Any) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }
