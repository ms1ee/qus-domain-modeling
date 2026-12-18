"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict, Optional

from algorithms.astar_solver import AStarSolver
from algorithms.base_solver import SearchResult
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

ALGORITHM_CLASSES = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}

_ALIASES = {
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm_name(name: Any) -> Optional[str]:
    """Return the canonical algorithm key ("dfs", "bfs", "astar") or None."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower()
    key = _ALIASES.get(key, key)
    return key if key in ALGORITHM_CLASSES else None


def _error_result(message: str) -> Dict[str, Any]:
    return SearchResult(error=message).to_dict()


class PathFinder:
    """Solve mazes with a named algorithm and return a result dictionary."""

    SUPPORTED_ALGORITHMS = tuple(ALGORITHM_CLASSES)

    def __init__(self) -> None:
        self.algorithm_name: Optional[str] = None
        self.last_result: Optional[SearchResult] = None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Solve the maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy integer matrix (0 = passage, 1 = wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict with keys found_solution, path, explored_nodes_count,
            path_length, search_time and error.
        """
        key = normalize_algorithm_name(algorithm)
        if key is None:
            return _error_result(
                f"Unsupported algorithm {algorithm!r}; choose from {list(self.SUPPORTED_ALGORITHMS)}"
            )
        solver = ALGORITHM_CLASSES[key]()
        self.algorithm_name = solver.algorithm_name
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # pragma: no cover - defensive guard
            return _error_result(f"{solver.algorithm_name} failed: {exc}")
        self.last_result = result
        return result.to_dict()
