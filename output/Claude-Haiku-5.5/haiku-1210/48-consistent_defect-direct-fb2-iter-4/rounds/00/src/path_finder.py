"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from typing import Any, Dict, List, Optional

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from config import SUPPORTED_SOLVERS, PATH_VALUE


class PathFinder:
    """Dispatch pathfinding requests to the requested algorithm."""

    def __init__(self) -> None:
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve the maze with "dfs", "bfs" or "astar".

        Returns a dict with ``found_solution``, ``path`` (end-to-start list of
        ``[row, col]``), ``explored_nodes_count``, ``path_length``,
        ``search_time``, ``visit_order``, ``algorithm`` and ``error``.
        Invalid input never raises; it yields ``error`` with a message.
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if key not in self._solvers:
            return self._error(
                algorithm,
                f"unsupported pathfinding algorithm {algorithm!r}; "
                f"choose from {', '.join(SUPPORTED_SOLVERS)}",
            )
        try:
            result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error(key, str(exc))
        result["algorithm"] = key
        result["error"] = None
        return result

    @staticmethod
    def is_valid_path(maze_matrix: Any, path: List[List[int]], start_point: Any, end_point: Any) -> bool:
        """Check a path (given end-to-start) for correctness.

        Verifies that the path starts at *start_point*, ends at *end_point*,
        contains only open cells and has unit steps between neighbours.
        """
        import numpy as np

        try:
            arr = np.asarray(maze_matrix)
            if not path:
                return False
            ordered = list(reversed(path))
            if list(ordered[0]) != [int(start_point[0]), int(start_point[1])]:
                return False
            if list(ordered[-1]) != [int(end_point[0]), int(end_point[1])]:
                return False
            for row, col in ordered:
                if not (0 <= row < arr.shape[0] and 0 <= col < arr.shape[1]):
                    return False
                if arr[row, col] != PATH_VALUE:
                    return False
            for (r1, c1), (r2, c2) in zip(ordered, ordered[1:]):
                if abs(r1 - r2) + abs(c1 - c2) != 1:
                    return False
            return True
        except (TypeError, ValueError, IndexError):
            return False

    @staticmethod
    def _error(algorithm: Any, message: str) -> Dict[str, Any]:
        return {
            "found_solution": False,
            "path": [],
            "path_length": 0,
            "explored_nodes_count": 0,
            "search_time": 0.0,
            "visit_order": [],
            "algorithm": algorithm,
            "error": message,
        }
