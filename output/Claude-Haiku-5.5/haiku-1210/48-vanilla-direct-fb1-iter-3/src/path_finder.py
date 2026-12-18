"""Unified pathfinding interface for DFS, BFS and A*."""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

import numpy as np

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import Cell, to_cell
from maze_validator import MazeValidator


class PathFinder:
    """Dispatches pathfinding requests to the algorithm modules."""

    ALGORITHMS = {
        "dfs": dfs_solver.solve,
        "bfs": bfs_solver.solve,
        "astar": astar_solver.solve,
    }

    def __init__(self) -> None:
        self._validator = MazeValidator()

    @staticmethod
    def normalize_algorithm(algorithm: Any) -> str:
        """Map user input such as 'A*' or 'a_star' to a supported key."""
        if not isinstance(algorithm, str):
            raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
        name = algorithm.strip().lower().replace("*", "star").replace("_", "").replace("-", "")
        if name not in PathFinder.ALGORITHMS:
            raise ValueError(f"unsupported pathfinding algorithm '{algorithm}'; choose from dfs, bfs, astar")
        return name

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve the maze with the requested algorithm.

        Returns a dict with keys: found_solution (bool), path (list of [row, col]),
        explored_nodes_count (int), path_length (int, number of cells in path),
        search_time (float seconds), algorithm (str), error (str or None).
        Invalid input never raises; the error key describes the problem.
        """
        failure: Dict[str, Any] = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": None,
            "error": None,
        }
        try:
            name = self.normalize_algorithm(algorithm)
        except ValueError as exc:
            failure["error"] = str(exc)
            return failure
        failure["algorithm"] = name

        errors = self._validator.check_matrix_format(maze_matrix)
        if errors:
            failure["error"] = "invalid maze matrix: " + "; ".join(errors)
            return failure

        start, error = self._check_endpoint(maze_matrix, start_point, "start_point")
        if error:
            failure["error"] = error
            return failure
        end, error = self._check_endpoint(maze_matrix, end_point, "end_point")
        if error:
            failure["error"] = error
            return failure

        result = self.ALGORITHMS[name](maze_matrix, start, end)
        result["algorithm"] = name
        result["error"] = None
        return result

    @staticmethod
    def _check_endpoint(maze: np.ndarray, point: Any, label: str) -> Tuple[Optional[Cell], Optional[str]]:
        cell = to_cell(point)
        if cell is None:
            return None, f"{label} must be a [row, column] pair of integers"
        r, c = cell
        h, w = maze.shape
        if not (0 <= r < h and 0 <= c < w):
            return None, f"{label} {list(cell)} is out of bounds for maze of shape {(h, w)}"
        if maze[r, c] != 0:
            return None, f"{label} {list(cell)} is a wall, not a path cell"
        return cell, None
