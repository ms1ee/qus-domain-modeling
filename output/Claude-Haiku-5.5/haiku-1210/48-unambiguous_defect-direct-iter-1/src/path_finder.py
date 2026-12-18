"""Pathfinding facade over the DFS, BFS and A* solvers."""

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import normalize_algorithm_name
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator


class PathFinder:
    """Solve mazes with a selectable algorithm."""

    def __init__(self):
        self._validator = MazeValidator()
        self._solvers = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D matrix, 0 = path, 1 = wall.
            start_point, end_point: [row, col] coordinates.

        Returns:
            dict with keys: success (bool), error (str or None), algorithm,
            found_solution (bool), path (list of [row, col]; empty if not found),
            explored_nodes_count (int), path_length (steps, int), search_time (s).
        """
        try:
            name = normalize_algorithm_name(algorithm)
            if name not in self._solvers:
                raise ValueError(
                    f"unsupported algorithm '{algorithm}'; choose from dfs, bfs, astar"
                )
            if start_point is None or end_point is None:
                raise ValueError("start_point and end_point are required")
            report = self._validator.check(
                maze_matrix, start_point, end_point, require_connected=False
            )
            if not report["valid"]:
                raise ValueError(report["message"])
            maze = np.asarray(maze_matrix)
            result = self._solvers[name](maze, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), algorithm)
        except Exception as exc:  # never crash the caller
            return self._failure(f"unexpected error: {exc}", algorithm)

        result.update({"success": True, "error": None, "algorithm": name})
        return result

    def validate_path(self, maze_matrix, path, start_point=None, end_point=None):
        """Delegate to MazeValidator.validate_path."""
        return self._validator.validate_path(maze_matrix, path, start_point, end_point)

    @staticmethod
    def _failure(message, algorithm):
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
