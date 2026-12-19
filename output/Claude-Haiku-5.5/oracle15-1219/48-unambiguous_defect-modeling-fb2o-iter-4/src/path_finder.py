"""Unified pathfinding facade over the DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Optional

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.common import SearchResult


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm.

    Attributes:
        heuristic: heuristic used by A* ("manhattan" or "euclidean").
        last_result: SearchResult of the most recent successful solve call.
    """

    ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self, heuristic: str = "manhattan") -> None:
        self.heuristic = heuristic
        self.last_result: Optional[SearchResult] = None

    def solve(self, algorithm: str, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze with the named algorithm.

        Returns:
            dict with keys found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm, error.
        """
        response = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in self.ALGORITHMS:
                raise ValueError(
                    f"unknown search algorithm {algorithm!r}; choose one of {self.ALGORITHMS}"
                )
            name = algorithm.lower()
            response["algorithm"] = name
            solver = self._make_solver(name)
            result = solver.solve(maze_matrix, start_point, end_point)
            self.last_result = result
            response.update(result.to_dict())
            response["algorithm"] = name
        except ValueError as exc:
            response["error"] = str(exc)
        except Exception as exc:  # keep the program from crashing
            response["error"] = f"unexpected error during search: {exc}"
        return response

    def _make_solver(self, name: str):
        if name == "dfs":
            return DFSSolver()
        if name == "bfs":
            return BFSSolver()
        return AStarSolver(self.heuristic)
