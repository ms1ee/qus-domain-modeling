"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

import numpy as np

from algorithms.astar_solver import AStarSolver
from algorithms.base import is_valid_path
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from maze_validator import MazeValidator


class PathFinder:
    """Solves mazes with a named algorithm and returns a plain dict result.

    solve(...) returns keys:
        found_solution (bool), path (list of [row, col]), explored_nodes_count (int),
        path_length (int, number of nodes on the path), search_time (float),
        algorithm (str), error (str or None)
    """

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.validator = MazeValidator(check_connectivity=False)
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.SOLVERS:
            return self._failure(algorithm, f"unsupported algorithm {algorithm!r}; "
                                            f"choose from {sorted(self.SOLVERS)}")

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._failure(key, "; ".join(validation["error_messages"]))

        maze = np.asarray(maze_matrix)
        start = (int(start_point[0]), int(start_point[1]))
        end = (int(end_point[0]), int(end_point[1]))
        try:
            result = self.SOLVERS[key]().solve(maze, start, end)
        except Exception as exc:  # keep the program alive on unexpected solver errors
            return self._failure(key, f"solver error: {exc}")

        if result.found and not is_valid_path(maze, result.path, start, end):
            return self._failure(key, "solver produced an invalid path")

        output = result.to_dict()
        output.update({"algorithm": key, "error": None})
        self.last_result = output
        return output

    @staticmethod
    def _failure(algorithm, message) -> dict:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
