"""Unified pathfinding entry point dispatching to DFS, BFS or A* solvers."""

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Solves mazes with a selected algorithm and returns a uniform result dictionary."""

    def __init__(self) -> None:
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    @staticmethod
    def supported_algorithms():
        return list(SUPPORTED_SOLVERS)

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve the maze.

        Returns a dict with keys: found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm, error. Invalid input sets `error`
        and found_solution=False instead of raising.
        """
        result: Dict[str, Any] = {
            "algorithm": str(algorithm),
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": None,
        }
        try:
            key = str(algorithm).strip().lower()
            if key not in self._solvers:
                raise ValueError(f"unsupported algorithm '{algorithm}'; choose from {list(SUPPORTED_SOLVERS)}")
            result["algorithm"] = key
            result.update(self._solvers[key].solve(maze_matrix, start_point, end_point))
        except (ValueError, TypeError) as exc:
            result["found_solution"] = False
            result["path"] = []
            result["path_length"] = 0
            result["error"] = str(exc)
        return result
