"""Unified pathfinding facade over the DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Optional

import numpy as np

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from maze_validator import MazeValidator

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Solves mazes with a selected algorithm and returns a result dictionary.

    The ``path`` is a list of [row, column] coordinates from start to end.
    ``path_length`` is the number of cells in that path.
    """

    def __init__(self, heuristic: str = "manhattan") -> None:
        self.algorithm_name: Optional[str] = None
        self.heuristic = heuristic
        self.validator = MazeValidator(strict_mode=False)
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Find a path with the given algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D maze (0 = open, 1 = wall).
            start_point: [row, column] start.
            end_point: [row, column] end.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm and error_message (None on success).
        """
        try:
            name = self._normalize_algorithm(algorithm)
            validation = self.validator.validate(maze_matrix, start_point, end_point)
            if not validation["valid"]:
                raise ValueError("; ".join(validation["error_messages"]))
            maze = np.asarray(maze_matrix)
            if name == "astar":
                solver = AStarSolver(self.heuristic)
            elif name == "bfs":
                solver = BFSSolver()
            else:
                solver = DFSSolver()
            result = solver.search(maze, start_point, end_point)
            self.algorithm_name = name
            self.last_result = result
            output = result.to_dict()
            output["algorithm"] = name
            output["error_message"] = None
            return output
        except (TypeError, ValueError) as exc:
            return self._error_result(algorithm, str(exc))

    @staticmethod
    def _normalize_algorithm(algorithm) -> str:
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
        name = algorithm.strip().lower()
        if name not in SUPPORTED_ALGORITHMS:
            raise ValueError(
                f"Unsupported algorithm '{algorithm}'. Choose from {list(SUPPORTED_ALGORITHMS)}"
            )
        return name

    @staticmethod
    def _error_result(algorithm, message: str) -> dict:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm if isinstance(algorithm, str) else None,
            "error_message": message,
        }
