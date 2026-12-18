"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from typing import Callable, Dict

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator
from utils.grid import parse_point

SOLVERS: Dict[str, Callable] = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


def normalize_algorithm_name(algorithm) -> str:
    """Normalize names such as 'A*', 'a-star', 'BFS' to 'astar', 'bfs'."""
    if not isinstance(algorithm, str):
        return ""
    return (
        algorithm.strip().lower()
        .replace("*", "star")
        .replace("-", "")
        .replace("_", "")
        .replace(" ", "")
    )


class PathFinder:
    """Find paths in binary maze matrices (0 = open, 1 = wall)."""

    SUPPORTED_ALGORITHMS = tuple(SOLVERS.keys())

    def __init__(self):
        self.validator = MazeValidator()

    @staticmethod
    def _failure(algorithm: str, message: str) -> dict:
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

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze with the requested algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: Binary maze matrix.
            start_point: [row, col] start.
            end_point: [row, col] end.

        Returns:
            dict with success, error, algorithm, found_solution, path (list of
            [row, col]), explored_nodes_count, path_length and search_time.
        """
        name = normalize_algorithm_name(algorithm)
        if name not in SOLVERS:
            return self._failure(
                str(algorithm),
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )

        arr, errors = self.validator.inspect_matrix(maze_matrix)
        if arr is None:
            return self._failure(name, "invalid maze matrix: " + "; ".join(errors))

        try:
            sp = parse_point(start_point)
            ep = parse_point(end_point)
        except ValueError as exc:
            return self._failure(name, f"invalid point: {exc}")

        point_errors = self.validator.check_points(arr, sp, ep)
        if point_errors:
            return self._failure(name, "; ".join(point_errors))

        result = SOLVERS[name](arr, sp, ep)
        result.update({"success": True, "error": None, "algorithm": name})
        return result
