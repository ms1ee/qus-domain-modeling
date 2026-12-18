"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import SOLVER_ALGORITHMS, normalize_algorithm_name

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


def _failure(algorithm, message):
    return {
        "found_solution": False,
        "path": [],
        "explored_nodes_count": 0,
        "path_length": 0,
        "search_time": 0.0,
        "algorithm": None,
        "error": message,
    }


class PathFinder:
    """Runs maze pathfinding algorithms by name."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive; "a*" accepted).
            maze_matrix: Maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start.
            end_point: [row, column] end.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int, number of steps),
            search_time (float seconds), algorithm (str) and error (str or None).
        """
        key = normalize_algorithm_name(algorithm)
        if key is None or key not in SOLVER_ALGORITHMS:
            return _failure(
                algorithm,
                f"unsupported pathfinding algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        result = SOLVERS[key](maze_matrix, start_point, end_point)
        result["algorithm"] = key
        return result

    @staticmethod
    def supported_algorithms():
        """Return the list of supported pathfinding algorithm keys."""
        return list(SOLVER_ALGORITHMS)
