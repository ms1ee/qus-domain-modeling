"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

import numpy as np

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import check_point, ensure_maze_array
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solves mazes with the algorithm named by the caller.

    Attributes:
        start_point: last validated start coordinate.
        end_point: last validated end coordinate.
        visited: visit-status matrix produced by the last search.
    """

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.solvers = {key: cls() for key, cls in self.SOLVERS.items()}
        self.start_point = None
        self.end_point = None
        self.visited = None

    @staticmethod
    def _normalize_algorithm(algorithm):
        if not isinstance(algorithm, str):
            raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
        key = algorithm.strip().lower()
        if key not in PathFinder.SOLVERS:
            raise ValueError(
                f"unsupported algorithm '{algorithm}'; choose from {', '.join(PathFinder.SOLVERS)}"
            )
        return key

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Returns:
            dict with keys found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm, error.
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
        try:
            key = self._normalize_algorithm(algorithm)
            result["algorithm"] = key
            maze = ensure_maze_array(maze_matrix)
            start = check_point(maze, start_point, "start_point")
            end = check_point(maze, end_point, "end_point")
            solver = self.solvers[key]
            raw = solver.solve(maze, start, end)
            self.start_point = start
            self.end_point = end
            self.visited = solver.visited
            result.update(
                found_solution=raw["found"],
                path=raw["path"],
                explored_nodes_count=raw["nodes_explored"],
                path_length=raw["path_length"],
                search_time=raw["search_time"],
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
