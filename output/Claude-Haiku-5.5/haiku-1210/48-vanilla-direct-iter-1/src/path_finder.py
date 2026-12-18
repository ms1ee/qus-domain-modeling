"""Unified pathfinding interface for DFS, BFS and A*."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


def normalize_algorithm_name(algorithm):
    """Map a user-supplied algorithm name to "dfs", "bfs" or "astar" (None if unknown)."""
    if not isinstance(algorithm, str):
        return None
    return ALGORITHM_ALIASES.get(algorithm.strip().lower())


class PathFinder:
    """Dispatch maze solving to the selected algorithm."""

    @staticmethod
    def _error(algorithm, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (also accepts "A*").
            maze_matrix: 2D matrix, 0 = path, 1 = wall.
            start_point: [row, col] start.
            end_point: [row, col] end.

        Returns:
            dict with found_solution, path ([[row, col], ...]), explored_nodes_count,
            path_length (number of cells on the path), search_time, algorithm, error.
            Invalid inputs yield found_solution False with an error message.
        """
        name = normalize_algorithm_name(algorithm)
        if name is None:
            return self._error(
                algorithm,
                f"unsupported pathfinding algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        try:
            result = SOLVERS[name](maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._error(name, str(exc))
        result["algorithm"] = name
        result["error"] = None
        return result
