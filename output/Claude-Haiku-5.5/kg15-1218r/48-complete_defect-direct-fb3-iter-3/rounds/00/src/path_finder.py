"""Unified pathfinding interface over DFS, BFS and A* solvers."""

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import to_point
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator


class PathFinder:
    """Runs a named pathfinding algorithm after validating its inputs."""

    def __init__(self):
        self._validator = MazeValidator()
        self._solvers = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    @staticmethod
    def _failure(message, algorithm):
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy.ndarray or list with 0 (path) and 1 (wall) values.
            start_point, end_point: [row, column] coordinates.

        Returns:
            dict with keys found_solution, path (list of [row, col]),
            explored_nodes_count, path_length, search_time, algorithm, error.
            On invalid input, error contains a description and found_solution is False.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self._solvers:
            return self._failure(
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar", algorithm
            )
        validation = self._validator.validate_for_search(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._failure("; ".join(validation["errors"]), name)

        grid = np.asarray(maze_matrix, dtype=np.uint8)
        start = to_point(start_point, "start_point")
        end = to_point(end_point, "end_point")
        try:
            raw = self._solvers[name](grid, start, end)
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(f"search failed: {exc}", name)

        return {
            "algorithm": name,
            "found_solution": bool(raw["found_solution"]),
            "path": raw["path"],
            "explored_nodes_count": int(raw["explored_nodes_count"]),
            "path_length": int(raw["path_length"]),
            "search_time": float(raw["search_time"]),
            "error": None,
        }
