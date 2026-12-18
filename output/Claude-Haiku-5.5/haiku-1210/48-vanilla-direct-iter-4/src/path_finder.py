"""Unified pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from algorithms.grid_utils import path_to_lists, prepare_search
from config import SUPPORTED_SOLVERS, normalize_algorithm_name


class PathFinder:
    """Solves mazes with a selected algorithm and returns a uniform result dict."""

    SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive, "a*" accepted).
            maze_matrix: uint8 maze matrix (0 path, 1 wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys:
                found_solution (bool), path (list of [row, col]),
                explored_nodes_count (int), path_length (int, number of cells in path),
                search_time (float seconds), error (str or None), algorithm (str or None).
        """
        try:
            name = normalize_algorithm_name(algorithm, SUPPORTED_SOLVERS)
            start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        try:
            result = self.SOLVERS[name](maze_matrix, start, end)
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(f"unexpected error during {name} search: {exc}")

        path = result["path"]
        return {
            "found_solution": bool(result["found_solution"]),
            "path": path_to_lists(path),
            "explored_nodes_count": int(result["explored_nodes_count"]),
            "path_length": len(path),
            "search_time": float(result["search_time"]),
            "error": None,
            "algorithm": name,
        }

    @staticmethod
    def _failure(message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
            "algorithm": None,
        }
