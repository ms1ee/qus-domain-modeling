"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from config import SOLVER_ALGORITHMS, normalize_algorithm_name

_SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


class PathFinder:
    """Dispatches path finding requests to the algorithm implementations."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive; "a*" accepted).
            maze_matrix: maze as an ndarray of 0/1 values.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        try:
            name = normalize_algorithm_name(algorithm, SOLVER_ALGORITHMS)
        except ValueError as exc:
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": str(algorithm),
                "error": str(exc),
            }
        result = _SOLVERS[name](maze_matrix, start_point, end_point)
        result["algorithm"] = name
        return result

    def solve_all(self, maze_matrix, start_point, end_point):
        """Run every solver and return a dict keyed by algorithm name."""
        return {
            name: self.solve(name, maze_matrix, start_point, end_point)
            for name in SOLVER_ALGORITHMS
        }
