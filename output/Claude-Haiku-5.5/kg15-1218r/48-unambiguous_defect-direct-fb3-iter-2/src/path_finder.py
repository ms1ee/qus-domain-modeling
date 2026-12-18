"""Unified pathfinding facade over DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Any, Callable, Dict

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import SOLVER_ALGORITHMS, normalize_algorithm_name

SOLVERS: Dict[str, Callable[..., Dict[str, Any]]] = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Runs a named pathfinding algorithm on a maze."""

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any,
              end_point: Any) -> Dict[str, Any]:
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D maze (0 = path, 1 = wall).
            start_point: [row, col] start.
            end_point: [row, col] end.

        Returns:
            dict with keys: algorithm, found_solution (bool), path (list of
            [row, col]), explored_nodes_count (int), path_length (int, steps),
            search_time (float seconds), error (str or None).
        """
        result: Dict[str, Any] = {
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": None,
        }
        try:
            name = normalize_algorithm_name(algorithm, SOLVER_ALGORITHMS)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result
        result["algorithm"] = name

        try:
            outcome = SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result
        except Exception as exc:  # never crash the caller
            result["error"] = f"unexpected error while solving: {exc}"
            return result

        result.update(outcome)
        return result
