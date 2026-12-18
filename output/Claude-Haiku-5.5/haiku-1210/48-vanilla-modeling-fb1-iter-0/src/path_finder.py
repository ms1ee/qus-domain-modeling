"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import SearchResult
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    ALGORITHMS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self) -> None:
        self.name = "PathFinder"

    @staticmethod
    def _to_dict(name: str, result: SearchResult) -> Dict[str, Any]:
        return {
            "found_solution": bool(result.found),
            "path": result.path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
            "algorithm": name,
            "error": result.error,
        }

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any,
              end_point: Any) -> Dict[str, Any]:
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D numeric ndarray with 0 = path and 1 = wall.
            start_point: [row, column].
            end_point: [row, column].

        Returns:
            dict with found_solution, path ([row, column] list), explored_nodes_count,
            path_length (number of steps), search_time, algorithm and error.
        """
        if not isinstance(algorithm, str) or algorithm.lower() not in self.ALGORITHMS:
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": None,
                "error": (f"unsupported algorithm {algorithm!r}; "
                          f"choose from {tuple(self.ALGORITHMS)}"),
            }
        name = algorithm.lower()
        solver = self.ALGORITHMS[name]()
        result = solver.solve(maze_matrix, start_point, end_point)
        return self._to_dict(name, result)
