"""Unified pathfinding facade over DFS, BFS and A* solvers."""

from typing import Dict, Tuple

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches to a named search algorithm and returns a result dict."""

    _SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self._solvers = {name: cls() for name, cls in self._SOLVERS.items()}

    @staticmethod
    def available_algorithms() -> Tuple[str, ...]:
        return tuple(PathFinder._SOLVERS.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> Dict[str, object]:
        """Solve the maze.

        Returns keys: found_solution, path, explored_nodes_count, path_length,
        search_time, algorithm. On invalid input an 'error' key is included
        and found_solution is False.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else str(algorithm)
        if name not in self._solvers:
            return self._error_result(
                name, f"unsupported algorithm '{algorithm}'; choose from "
                      f"{', '.join(self.available_algorithms())}")
        try:
            return self._solvers[name].solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_result(name, str(exc))

    @staticmethod
    def _error_result(name: str, message: str) -> Dict[str, object]:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": name,
            "error": message,
        }
