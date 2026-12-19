"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from config import SUPPORTED_SOLVERS, normalize_algorithm_name
from algorithms.dfs_solver import solve_dfs
from algorithms.bfs_solver import solve_bfs
from algorithms.astar_solver import solve_astar


class PathFinder:
    """Solve mazes with a selected pathfinding algorithm."""

    SOLVERS = {
        "dfs": solve_dfs,
        "bfs": solve_bfs,
        "astar": solve_astar,
    }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: maze with 0 (path) and 1 (wall).
            start_point: [row, column].
            end_point: [row, column].

        Returns:
            dict with found_solution (bool), path (list of [row, column]),
            explored_nodes_count (int), path_length (int, steps), search_time
            (float seconds), algorithm (str) and error (str or None).
        """
        name = normalize_algorithm_name(algorithm, SUPPORTED_SOLVERS)
        if name is None:
            return self._failure(
                f"unsupported search algorithm {algorithm!r}; "
                f"expected one of {SUPPORTED_SOLVERS}",
                algorithm,
            )
        try:
            result = self.SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc), name)
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(f"unexpected search error: {exc}", name)
        result["algorithm"] = name
        result["error"] = None
        return result

    @staticmethod
    def _failure(message, algorithm):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
