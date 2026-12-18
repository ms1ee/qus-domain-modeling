"""Pathfinding facade selecting DFS, BFS or A*."""

from __future__ import annotations

from typing import Optional

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm_name(name) -> Optional[str]:
    """Canonical solver key ("dfs", "bfs", "astar") or None if unknown."""
    if not isinstance(name, str):
        return None
    return _ALIASES.get(name.strip().lower())


class PathFinder:
    """Runs a named search algorithm on a maze and returns a plain dict."""

    def __init__(self) -> None:
        self.name = "PathFinder"
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze.

        Returns keys: found_solution, path (start -> end, list of [row, col]),
        explored_nodes_count, path_length (number of steps), search_time,
        algorithm, visit_order, peak_memory_entries, error (None on success).
        """
        key = normalize_algorithm_name(algorithm)
        if key is None:
            return self._error(
                algorithm, f"unknown algorithm {algorithm!r}; choose from 'dfs', 'bfs', 'astar'"
            )
        try:
            result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # pragma: no cover - defensive
            return self._error(key, f"unexpected error in {key} search: {exc}")
        return {
            "found_solution": bool(result.found),
            "path": result.path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
            "algorithm": key,
            "visit_order": result.visit_order,
            "peak_memory_entries": int(result.peak_memory_entries),
            "error": result.error,
        }

    @staticmethod
    def _error(algorithm, message: str) -> dict:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": str(algorithm),
            "visit_order": [],
            "peak_memory_entries": 0,
            "error": message,
        }
