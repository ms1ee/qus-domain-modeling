"""Unified path-finding facade over DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.base import prepare_search
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches path searches to the selected algorithm.

    Attributes:
        algorithm_name: Name of the last algorithm successfully executed.
    """

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self) -> None:
        self.algorithm_name = None

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Find a path with the requested algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: Start coordinate [row, column].
            end_point: End coordinate [row, column].

        Returns:
            Dictionary with found_solution, path, explored_nodes_count,
            path_length, search_time, success, algorithm and error. Invalid
            input yields success False and a descriptive error message.
        """
        result: Dict[str, Any] = {
            "success": False,
            "found_solution": False,
            "algorithm": algorithm,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in self.SOLVERS:
                raise ValueError(
                    f"unknown path-finding algorithm {algorithm!r}; expected 'dfs', 'bfs' or 'astar'"
                )
            alg = algorithm.lower()
            grid, start, end = prepare_search(maze_matrix, start_point, end_point)
            solver = self.SOLVERS[alg]()
            outcome = solver.solve(grid, start, end)
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
            return result

        self.algorithm_name = alg
        result.update(
            {
                "success": True,
                "found_solution": outcome.found,
                "algorithm": alg,
                "path": outcome.path,
                "explored_nodes_count": outcome.nodes_explored,
                "path_length": outcome.path_length,
                "search_time": outcome.search_time,
            }
        )
        return result
