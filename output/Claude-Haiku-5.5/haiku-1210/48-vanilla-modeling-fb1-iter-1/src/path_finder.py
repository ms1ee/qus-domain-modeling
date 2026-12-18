"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import SolveResult
from algorithms.dfs_solver import DFSSolver

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Runs a named pathfinding algorithm and returns a plain dictionary."""

    def __init__(self, astar_heuristic: str = "manhattan") -> None:
        self.astar_heuristic: str = astar_heuristic
        self.algorithm_name: str = ""
        self.maze_matrix = None
        self.start_point = None
        self.end_point = None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Solve the maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive; "a*" accepted).
            maze_matrix: uint8 matrix with 0 for paths and 1 for walls.
            start_point: [row, col] start.
            end_point: [row, col] end.

        Returns:
            dict with keys: found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str), error (str or None).
        """
        response: Dict[str, Any] = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": None,
        }
        try:
            name = self._normalize(algorithm)
            solver = self._create_solver(name)
            result: SolveResult = solver.solve(maze_matrix, start_point, end_point)
            self.algorithm_name = name
            self.maze_matrix = maze_matrix
            self.start_point = start_point
            self.end_point = end_point
            response.update(
                found_solution=result.found,
                path=result.path,
                explored_nodes_count=result.nodes_explored,
                path_length=result.path_length,
                search_time=result.search_time,
                algorithm=name,
            )
        except (ValueError, TypeError) as exc:
            response["error"] = str(exc)
        except Exception as exc:  # keep the program alive on unexpected failures
            response["error"] = f"Unexpected error during pathfinding: {exc}"
        return response

    def _create_solver(self, name: str):
        if name == "dfs":
            return DFSSolver()
        if name == "bfs":
            return BFSSolver()
        return AStarSolver(self.astar_heuristic)

    @staticmethod
    def _normalize(algorithm) -> str:
        if not isinstance(algorithm, str):
            raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
        key = algorithm.strip().lower()
        key = {"a*": "astar", "a_star": "astar"}.get(key, key)
        if key not in SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"Unsupported pathfinding algorithm '{algorithm}'. "
                f"Supported: {', '.join(SUPPORTED_ALGORITHMS)}"
            )
        return key
