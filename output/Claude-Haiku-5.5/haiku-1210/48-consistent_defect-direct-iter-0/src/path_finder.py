"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import make_search_result, normalize_name
from config import SOLVING_ALGORITHMS

_SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D numpy array (0 = path, 1 = wall).
            start_point, end_point: [row, col] coordinates.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm, error (None on success).
        """
        name = normalize_name(algorithm, SOLVING_ALGORITHMS)
        if name is None:
            return make_search_result(str(algorithm), False, [], 0, 0.0, 0,
                                      f"Unsupported algorithm {algorithm!r}; choose from "
                                      f"{SOLVING_ALGORITHMS}")
        return _SOLVERS[name](maze_matrix, start_point, end_point)
