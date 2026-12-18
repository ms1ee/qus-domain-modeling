"""Path finding facade over the DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import build_error_result, normalize_solver_name

_SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


class PathFinder:
    """Dispatches path finding requests to the selected algorithm."""

    def solve(
        self,
        algorithm: str,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
    ) -> Dict[str, Any]:
        """Solve the maze with the given algorithm ("dfs", "bfs" or "astar").

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count, path_length, search_time, and success/error.
        """
        try:
            key = normalize_solver_name(algorithm)
        except (TypeError, ValueError) as exc:
            return build_error_result(None, str(exc))
        try:
            return _SOLVERS[key](maze_matrix, start_point, end_point)
        except Exception as exc:
            return build_error_result(key, str(exc))
