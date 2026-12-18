"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import SearchResult
from algorithms.dfs_solver import DFSSolver

SOLVER_CLASSES = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}


class PathFinder:
    """Facade that runs a named pathfinding algorithm on a maze."""

    def __init__(self) -> None:
        self.name = "PathFinder"
        self.maze_matrix = None

    @staticmethod
    def supported_algorithms():
        """Return the names of supported pathfinding algorithms."""
        return sorted(SOLVER_CLASSES.keys())

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve the maze with ``algorithm`` ("dfs", "bfs" or "astar").

        Returns a dictionary with keys:
            success (bool), error (str or None), algorithm (str),
            found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float).
        Errors never raise; they are reported through the ``error`` key.
        """
        try:
            if not isinstance(algorithm, str):
                raise TypeError(f"Algorithm name must be a string, got {type(algorithm).__name__}.")
            key = algorithm.strip().lower()
            if key == "a*":
                key = "astar"
            if key not in SOLVER_CLASSES:
                raise ValueError(
                    f"Unknown pathfinding algorithm '{algorithm}'. "
                    f"Supported: {', '.join(self.supported_algorithms())}."
                )
            self.maze_matrix = maze_matrix
            solver = SOLVER_CLASSES[key]()
            result: SearchResult = solver.solve(maze_matrix, start_point, end_point)
            return {
                "success": True,
                "error": None,
                "algorithm": key,
                "found_solution": result.found,
                "path": result.path,
                "explored_nodes_count": result.nodes_explored,
                "path_length": result.path_length,
                "search_time": result.search_time,
            }
        except (TypeError, ValueError) as exc:
            return self._error(algorithm, str(exc))
        except Exception as exc:  # pragma: no cover - defensive guard
            return self._error(algorithm, f"Unexpected error during pathfinding: {exc}")

    @staticmethod
    def _error(algorithm: Any, message: str) -> Dict[str, Any]:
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
