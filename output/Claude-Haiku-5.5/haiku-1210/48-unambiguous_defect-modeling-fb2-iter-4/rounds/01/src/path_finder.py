"""High-level pathfinding facade (DFS, BFS, A*)."""
from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    ALGORITHMS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.name = "PathFinder"

    def solve(self, algorithm: str, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Find a path between two points.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D array, 0 = path, 1 = wall.
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with keys: found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str), error (str or None).
        """
        key = algorithm.lower().strip() if isinstance(algorithm, str) else None
        if key not in self.ALGORITHMS:
            return self._failure(f"unsupported algorithm {algorithm!r}; expected 'dfs', 'bfs' or 'astar'")
        try:
            solver = self.ALGORITHMS[key]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(str(exc), key)
        except Exception as exc:  # pragma: no cover - safety net
            return self._failure(f"unexpected error during search: {exc}", key)

        return {
            "algorithm": key,
            "found_solution": result.found,
            "path": result.path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
            "error": None,
        }

    @staticmethod
    def _failure(message: str, algorithm: Any = None) -> Dict[str, Any]:
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
