"""Unified path finding interface dispatching to DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs

SOLVERS: Dict[str, Callable[[Any, Any, Any], Dict[str, Any]]] = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}

_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm_name(name: Any) -> Optional[str]:
    """Map an algorithm name (e.g. 'A*', 'BFS') to its canonical key, or None."""
    if not isinstance(name, str):
        return None
    return _ALIASES.get(name.strip().lower())


class PathFinder:
    """Facade over the pathfinding algorithms."""

    def solve(
        self,
        algorithm: Any,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
    ) -> Dict[str, Any]:
        """Solve the maze with the requested algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive; "A*" accepted).
            maze_matrix: Maze matrix with 0 = open and 1 = wall.
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            Dictionary with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None). Never raises for bad input.
        """
        response: Dict[str, Any] = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": None,
            "error": None,
        }
        name = normalize_algorithm_name(algorithm)
        if name is None:
            response["error"] = (
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar"
            )
            return response
        response["algorithm"] = name
        try:
            result = SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            response["error"] = str(exc)
            return response
        result["algorithm"] = name
        result["error"] = None
        return result
