"""Unified pathfinding facade delegating to DFS, BFS or A* solvers."""

from typing import Optional

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
}


class PathFinder:
    """Dispatches path searches to the requested algorithm."""

    def __init__(self) -> None:
        self.algorithm_name: Optional[str] = None

    @staticmethod
    def normalize_algorithm(name) -> Optional[str]:
        """Map user-supplied names (e.g. 'A*') to canonical keys or None."""
        if not isinstance(name, str):
            return None
        return ALGORITHM_ALIASES.get(name.strip().lower())

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze.

        Returns a dict with keys: found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm, error.
        """
        key = self.normalize_algorithm(algorithm)
        if key is None:
            return self._failure(
                algorithm,
                f"unsupported pathfinding algorithm {algorithm!r}; expected 'dfs', 'bfs' or 'astar'",
            )
        self.algorithm_name = key
        solver = SOLVERS[key]()
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError, IndexError) as exc:
            return self._failure(key, str(exc))
        return {
            "algorithm": key,
            "found_solution": result.found_solution,
            "path": result.path,
            "explored_nodes_count": result.nodes_explored,
            "path_length": result.path_length,
            "search_time": result.search_time,
            "error": result.error,
        }

    @staticmethod
    def _failure(algorithm, message: str) -> dict:
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
