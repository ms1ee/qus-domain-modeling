"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import astar_solve
from algorithms.bfs_solver import bfs_solve
from algorithms.dfs_solver import dfs_solve
from algorithms.grid_utils import is_valid_path, validate_search_inputs

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm_name(name):
    """Return the canonical algorithm key ("dfs", "bfs", "astar") or None."""
    if not isinstance(name, str):
        return None
    return ALGORITHM_ALIASES.get(name.strip().lower())


class PathFinder:
    """Dispatches pathfinding requests and never raises for invalid input."""

    SOLVERS = {"dfs": dfs_solve, "bfs": bfs_solve, "astar": astar_solve}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D 0/1 maze matrix (0 = path, 1 = wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with found_solution, path (list of [row, col]),
            explored_nodes_count, path_length, search_time, path_valid,
            algorithm and error (None on success).
        """
        key = normalize_algorithm_name(algorithm)
        if key is None:
            return self._error_result(
                algorithm, f"unsupported algorithm {algorithm!r}; choose from 'dfs', 'bfs', 'astar'"
            )
        try:
            grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
            result = self.SOLVERS[key](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_result(key, str(exc))
        result["path_valid"] = bool(result["found_solution"] and is_valid_path(grid, result["path"], start, end))
        return result

    @staticmethod
    def _error_result(algorithm, message):
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "path_valid": False,
            "error": message,
        }
