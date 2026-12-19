"""Pathfinding facade over DFS, BFS and A* solvers."""

from __future__ import annotations

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to the requested algorithm.

    Paths are returned as lists of [row, column] coordinates from start to end.
    path_length is the number of coordinates on the path (0 when no path exists).
    """

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze with the requested algorithm ("dfs", "bfs" or "astar")."""
        try:
            if not isinstance(algorithm, str):
                raise ValueError(f"algorithm must be a string, got {type(algorithm).__name__}")
            key = algorithm.strip().lower()
            if key not in self.SOLVERS:
                raise ValueError(
                    f"Unsupported pathfinding algorithm {algorithm!r}; choose 'dfs', 'bfs' or 'astar'"
                )
            result = self.SOLVERS[key]().solve(maze_matrix, start_point, end_point)
            return {
                "success": True,
                "algorithm": key,
                "found_solution": bool(result.found),
                "path": result.path,
                "explored_nodes_count": int(result.nodes_explored),
                "search_time": float(result.search_time),
                "path_length": int(result.path_length),
                "error": None,
            }
        except ValueError as exc:
            return self._failure(str(exc))
        except Exception as exc:  # keep the program alive on unexpected failures
            return self._failure(f"Unexpected pathfinding error: {exc}")

    @staticmethod
    def _failure(message: str) -> dict:
        return {
            "success": False,
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "search_time": 0.0,
            "path_length": 0,
            "error": message,
        }
