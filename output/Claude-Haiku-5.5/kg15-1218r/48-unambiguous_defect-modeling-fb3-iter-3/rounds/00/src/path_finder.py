"""Unified pathfinding entry point dispatching to DFS, BFS or A*."""

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import normalize_point
from algorithms.dfs_solver import DFSSolver

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Solve mazes with a selected algorithm and return plain dict results."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.algorithm_name = None
        self.start_point = None
        self.end_point = None

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any,
              end_point: Any) -> Dict[str, Any]:
        """Solve the maze.

        Returns a dict with keys: algorithm, error, found_solution, path,
        explored_nodes_count, path_length, search_time. Errors never raise;
        they are reported in the ``error`` key.
        """
        key = str(algorithm).lower().strip() if algorithm is not None else ""
        if key not in self.SOLVERS:
            return self._failure(key, f"unsupported pathfinding algorithm {algorithm!r}; "
                                      "choose from dfs, bfs, astar")
        try:
            solver = self.SOLVERS[key]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(key, str(exc))
        except Exception as exc:  # keep the program running on unexpected errors
            return self._failure(key, f"unexpected search error: {exc}")

        self.algorithm_name = key
        self.start_point = list(normalize_point(start_point, "start_point"))
        self.end_point = list(normalize_point(end_point, "end_point"))
        return {
            "algorithm": key,
            "error": None,
            "found_solution": result.found_solution,
            "path": result.path_coordinates,
            "explored_nodes_count": result.nodes_explored,
            "path_length": result.path_length,
            "search_time": result.search_time,
        }

    @staticmethod
    def _failure(key: str, message: str) -> Dict[str, Any]:
        return {
            "algorithm": key,
            "error": message,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }
