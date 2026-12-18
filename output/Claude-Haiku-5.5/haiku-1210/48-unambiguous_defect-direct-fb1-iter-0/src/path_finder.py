"""Pathfinder facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import normalize_solver_name

_SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Unified interface for maze pathfinding algorithms."""

    def available_algorithms(self):
        """Return the sorted list of supported solver names."""
        return sorted(_SOLVERS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two [row, column] points.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive; "A*" also accepted).
            maze_matrix: 2-D array, 0 = path, 1 = wall.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int, number of cells on
            the path including start and end), search_time (seconds),
            algorithm (str) and error (str or None).
        """
        name = normalize_solver_name(algorithm)
        if name is None:
            return {
                "algorithm": algorithm,
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "error": (
                    f"unsupported pathfinding algorithm {algorithm!r}; "
                    f"choose from {self.available_algorithms()}"
                ),
            }
        try:
            return _SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # keep the program running on unexpected input
            return {
                "algorithm": name,
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "error": f"pathfinding failed: {exc}",
            }
