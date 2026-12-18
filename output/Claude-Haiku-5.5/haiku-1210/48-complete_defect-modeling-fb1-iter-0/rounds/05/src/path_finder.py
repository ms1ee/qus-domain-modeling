"""Pathfinding facade dispatching to DFS, BFS or A* solvers."""

from __future__ import annotations

from typing import Any, Dict, Optional

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


def normalize_pathfinding_name(algorithm: Any) -> Optional[str]:
    """Map user spellings such as 'DFS', 'A*', 'a_star' to 'dfs', 'bfs', 'astar'.

    Returns None when the input is not a string.
    """
    if not isinstance(algorithm, str):
        return None
    key = algorithm.strip().lower()
    for token in (" ", "_", "-"):
        key = key.replace(token, "")
    key = key.replace("*", "star")
    return key


class PathFinder:
    """Solves mazes with a selected pathfinding algorithm."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self) -> None:
        self.name = "PathFinder"

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Find a path from start to end.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive; "A*" is accepted).
            maze_matrix: 2D matrix of 0 (open) and 1 (wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            Dict with keys: success, error, algorithm, found_solution (bool),
            path (list of [row, col]), explored_nodes_count (int),
            path_length (int, number of cells), search_time (float seconds).
        """
        key = normalize_pathfinding_name(algorithm)
        if key not in self.SOLVERS:
            return self._error(algorithm, f"unsupported pathfinding algorithm '{algorithm}'; choose from dfs, bfs, astar")
        try:
            result = self.SOLVERS[key]().solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error(key, str(exc))
        except Exception as exc:  # defensive: never crash the caller
            return self._error(key, f"unexpected search failure: {exc}")
        return {
            "success": True,
            "error": None,
            "algorithm": key,
            "found_solution": bool(result.found),
            "path": result.path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
        }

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
