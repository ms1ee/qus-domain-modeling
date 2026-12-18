"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from config import SUPPORTED_SOLVERS
from maze_validator import MazeValidator


class PathFinder:
    """Dispatch pathfinding requests to the appropriate solver."""

    def __init__(self) -> None:
        self.validator = MazeValidator()
        self._solvers = {
            "dfs": DFSSolver,
            "bfs": BFSSolver,
            "astar": AStarSolver,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> Dict:
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D maze (0 = path, 1 = wall).
            start_point: [row, column].
            end_point: [row, column].

        Returns:
            dict with keys found_solution (bool), path (list of [row, column]),
            explored_nodes_count (int), path_length (int, number of cells),
            search_time (float, seconds), algorithm (str) and error (str or None).
        """
        result = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": None,
            "error": None,
        }

        if not isinstance(algorithm, str) or algorithm.strip().lower() not in SUPPORTED_SOLVERS:
            result["error"] = (
                f"Unsupported pathfinding algorithm '{algorithm}'. "
                f"Supported: {', '.join(SUPPORTED_SOLVERS)}"
            )
            return result
        name = algorithm.strip().lower()
        result["algorithm"] = name

        validation = self.validator.validate(
            maze_matrix, start_point, end_point, check_connectivity=False
        )
        if not validation["valid"]:
            result["error"] = "; ".join(validation["error_messages"])
            return result

        solver = self._solvers[name]()
        try:
            outcome = solver.solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            result["error"] = str(exc)
            return result
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"Pathfinding failed unexpectedly: {exc}"
            return result

        result.update(
            found_solution=outcome.found,
            path=outcome.path,
            explored_nodes_count=outcome.nodes_explored,
            path_length=outcome.path_length,
            search_time=outcome.search_time,
        )
        return result
