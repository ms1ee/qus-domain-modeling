"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import error_result

SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}
ALIASES = {"a*": "astar", "a_star": "astar"}


class PathFinder:
    """Dispatch pathfinding requests to the selected algorithm."""

    @staticmethod
    def available_algorithms():
        """Return the list of supported algorithm keys."""
        return list(SOLVERS)

    @staticmethod
    def normalize_algorithm(algorithm):
        """Return the canonical algorithm key, or None if unknown."""
        if not isinstance(algorithm, str):
            return None
        key = algorithm.strip().lower()
        key = ALIASES.get(key, key)
        return key if key in SOLVERS else None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the named algorithm.

        Parameters:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D 0/1 maze (0 = path, 1 = wall).
            start_point, end_point: [row, col] coordinates.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, message and algorithm.
        """
        key = self.normalize_algorithm(algorithm)
        if key is None:
            result = error_result(
                f"Unknown algorithm {algorithm!r}; choose from {sorted(SOLVERS)}"
            )
            result["algorithm"] = str(algorithm)
            return result
        result = SOLVERS[key](maze_matrix, start_point, end_point)
        result["algorithm"] = key
        return result
