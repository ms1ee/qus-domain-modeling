"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict, List

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs


def _error_result(algorithm: Any, message: str) -> Dict[str, Any]:
    return {
        "algorithm": algorithm,
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "error": message,
    }


class PathFinder:
    """Dispatches solve requests to the requested algorithm."""

    SOLVERS = {
        "dfs": solve_dfs,
        "bfs": solve_bfs,
        "astar": solve_astar,
    }

    def available_algorithms(self) -> List[str]:
        """Return the names of supported pathfinding algorithms."""
        return list(self.SOLVERS.keys())

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve the maze with the named algorithm ("dfs", "bfs" or "astar").

        Returns a dict with keys: found_solution (bool), path (list of [row, col]),
        explored_nodes_count (int), path_length (int, number of steps), search_time
        (seconds), algorithm, error (None or a message). Invalid input produces
        found_solution False and a descriptive error instead of an exception.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.SOLVERS:
            return _error_result(
                algorithm,
                f"unsupported algorithm {algorithm!r}; expected one of {list(self.SOLVERS)}",
            )
        try:
            return self.SOLVERS[name](maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return _error_result(name, str(exc))
