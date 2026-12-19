"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import make_result

SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


class PathFinder:
    """Unified interface for maze pathfinding algorithms."""

    def available_algorithms(self) -> list:
        """Return the names of supported pathfinding algorithms."""
        return list(SOLVERS.keys())

    def solve(self, algorithm: Any, maze_matrix: Any, start_point: Any,
              end_point: Any) -> Dict[str, Any]:
        """Solve a maze with the named algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive).
            maze_matrix: numpy.ndarray maze with values 0 (path) and 1 (wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            Dict with found_solution, path (list of [row, col]),
            explored_nodes_count, path_length, search_time and error.
            On invalid input, found_solution is False and error describes the problem.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in SOLVERS:
            return make_result(False, [], 0, 0.0,
                               f"unsupported algorithm {algorithm!r}; choose from {list(SOLVERS)}")
        try:
            return SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return make_result(False, [], 0, 0.0, f"pathfinding failed: {exc}")
