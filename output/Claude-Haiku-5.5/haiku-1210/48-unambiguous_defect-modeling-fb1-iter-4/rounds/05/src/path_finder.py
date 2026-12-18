"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from __future__ import annotations

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}


class PathFinder:
    """Dispatches pathfinding requests to the appropriate solver.

    ``solve`` always returns a dict and never raises for bad input.
    """

    def __init__(self) -> None:
        self.algorithm_name: str | None = None
        self.visited = None

    @staticmethod
    def available_algorithms() -> list[str]:
        return sorted(SOLVERS)

    @staticmethod
    def normalize_name(algorithm) -> str | None:
        if not isinstance(algorithm, str):
            return None
        key = algorithm.lower().strip()
        key = ALIASES.get(key, key)
        return key if key in SOLVERS else None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Find a path.

        Returns keys: found_solution, path, explored_nodes_count, path_length,
        search_time, algorithm, error.
        """
        key = self.normalize_name(algorithm)
        if key is None:
            return self._error_dict(
                f"Unsupported pathfinding algorithm '{algorithm}'. "
                f"Choose from {self.available_algorithms()}."
            )
        try:
            solver = SOLVERS[key]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return self._error_dict(f"Pathfinding failed: {exc}")

        self.algorithm_name = key
        self.visited = getattr(solver, "visited", None)
        return {
            "found_solution": bool(result.found),
            "path": result.path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
            "algorithm": key,
            "error": result.error,
        }

    @staticmethod
    def _error_dict(message: str) -> dict:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": None,
            "error": message,
        }
