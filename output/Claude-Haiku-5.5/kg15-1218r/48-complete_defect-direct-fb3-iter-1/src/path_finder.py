"""Unified pathfinding facade for DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from grid_utils import error_result, point_to_list, prepare_search

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Dispatch maze solving requests to the concrete algorithms."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive, "a*" accepted).
            maze_matrix: 2-D array of 0 (open) and 1 (wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm, start_point, end_point and error.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name == "a*":
            name = "astar"
        if name not in SOLVERS:
            return error_result(
                f"unsupported search algorithm {algorithm!r}; choose from {sorted(SOLVERS)}",
                algorithm)
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return error_result(str(exc), name)
        try:
            result = SOLVERS[name](maze, start, end)
        except Exception as exc:  # defensive: never crash the caller
            return error_result(f"unexpected error during {name} search: {exc}", name)
        result.update({
            "algorithm": name,
            "start_point": point_to_list(start),
            "end_point": point_to_list(end),
            "error": None,
        })
        return result
