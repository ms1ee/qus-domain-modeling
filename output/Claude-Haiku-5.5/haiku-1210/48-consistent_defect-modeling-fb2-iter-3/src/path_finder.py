"""Unified pathfinding facade dispatching to the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Callable, Dict

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import build_result

SOLVERS: Dict[str, Callable[[Any, Any, Any], Dict[str, Any]]] = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}
SUPPORTED_ALGORITHMS = tuple(SOLVERS)


class PathFinder:
    """Runs a named pathfinding algorithm on a maze."""

    def __init__(self) -> None:
        self.algorithm_name: str = ""

    def solve(
        self, algorithm: Any, maze_matrix: Any, start_point: Any, end_point: Any
    ) -> Dict[str, Any]:
        """Solve the maze with ``algorithm`` ("dfs", "bfs" or "astar").

        Returns a dict with found_solution, path, explored_nodes_count,
        path_length (-1 when no path), search_time, visit_order, error and algorithm.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else ""
        if name not in SOLVERS:
            result = build_result(
                False,
                [],
                0,
                0.0,
                error=f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
            result["algorithm"] = str(algorithm)
            return result
        try:
            result = SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            result = build_result(False, [], 0, 0.0, error=f"unexpected solver error: {exc}")
        result["algorithm"] = name
        self.algorithm_name = name
        return result
