"""Unified pathfinding entry point that dispatches to the solver modules."""

import numpy as np

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import parse_point
from algorithms.dfs_solver import DFSSolver
from maze_validator import MazeValidator

SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}


class PathFinder:
    """Runs a named pathfinding algorithm after validating the input."""

    ALGORITHMS = tuple(SOLVERS)

    def __init__(self):
        self.validator = MazeValidator()
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm ("dfs", "bfs" or "astar").

        Returns a dict with keys:
          found_solution (bool), path (list of [row, col]),
          explored_nodes_count (int), path_length (int), search_time (float),
          success (bool), error (str or None), algorithm (str).
        """
        name = str(algorithm).strip().lower() if algorithm is not None else ""
        if name not in SOLVERS:
            return self._error(
                f"unknown algorithm '{algorithm}'; choose from {', '.join(self.ALGORITHMS)}",
                name or None,
            )

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._error(validation["error"], name)

        try:
            maze = np.asarray(maze_matrix).astype(np.uint8)
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
            result = SOLVERS[name]().solve(maze, start, end)
        except (TypeError, ValueError, RuntimeError) as exc:
            return self._error(str(exc), name)

        output = result.to_dict()
        output.update({"success": True, "error": None, "algorithm": name})
        self.last_result = output
        return output

    @staticmethod
    def _error(message, algorithm):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "success": False,
            "error": message,
            "algorithm": algorithm,
        }
