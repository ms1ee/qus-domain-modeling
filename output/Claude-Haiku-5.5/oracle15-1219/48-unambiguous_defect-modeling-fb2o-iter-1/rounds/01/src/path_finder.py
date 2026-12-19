"""Unified path finding facade for DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from config import normalize_algorithm_name


class PathFinder:
    """Dispatches path finding requests to the concrete solvers."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.last_result = None

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive, "A*" accepted).
            maze_matrix: 2-D numpy array, 0 = path, 1 = wall.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict: found_solution (bool), path ([row, col] list), explored_nodes_count,
                  path_length (number of cells), search_time (seconds), success, error, algorithm.
        """
        try:
            key = normalize_algorithm_name(algorithm)
        except TypeError as exc:
            return self._failure(None, str(exc))
        if key not in self.SOLVERS:
            return self._failure(
                algorithm, f"unsupported search algorithm {algorithm!r}; choose from {sorted(self.SOLVERS)}"
            )
        try:
            result = self.SOLVERS[key]().solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(key, str(exc))
        except Exception as exc:  # never crash the caller
            return self._failure(key, f"search failed: {exc}")

        result["success"] = True
        result["error"] = None
        result["algorithm"] = key
        self.last_result = result
        return result
