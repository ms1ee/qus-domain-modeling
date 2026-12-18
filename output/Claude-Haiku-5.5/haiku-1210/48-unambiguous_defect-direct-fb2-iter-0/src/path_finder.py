"""Unified path-finding entry point over the DFS, BFS and A* solvers."""

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator

SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}


class PathFinder:
    """Solves mazes with a selected algorithm and reports uniform results."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D array of 0 (path) and 1 (wall).
            start_point: [row, col] of an open cell.
            end_point: [row, col] of an open cell.

        Returns:
            dict with keys: success (bool), error (str or None), algorithm,
            found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float).
        """
        algo = algorithm.lower() if isinstance(algorithm, str) else None
        if algo not in SOLVERS:
            return self._failure(
                algo,
                f"unsupported algorithm {algorithm!r}; expected one of {sorted(SOLVERS)}",
            )
        try:
            report = MazeValidator().validate_structure(maze_matrix, start_point, end_point)
            if not report["valid"]:
                return self._failure(algo, report["error_message"])
            maze = np.asarray(maze_matrix, dtype=np.uint8)
            result = SOLVERS[algo](maze, start_point, end_point)
        except ValueError as exc:
            return self._failure(algo, str(exc))
        except Exception as exc:  # keep the program running on unexpected errors
            return self._failure(algo, f"unexpected error while solving: {exc}")

        result["success"] = True
        result["error"] = None
        result["algorithm"] = algo
        return result

    @staticmethod
    def _failure(algo, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algo,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }
