"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
_ALIASES = {"dfs": "dfs", "bfs": "bfs", "astar": "astar", "a*": "astar", "a_star": "astar"}


def normalize_algorithm_name(name):
    """Return the canonical solver name, or None when unsupported."""
    if not isinstance(name, str):
        return None
    return _ALIASES.get(name.strip().lower())


class PathFinder:
    """Solves mazes with a selected pathfinding algorithm."""

    def __init__(self):
        self.algorithm_name = None
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two points.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D matrix with 0 = open and 1 = wall.
            start_point: [row, column] starting coordinate.
            end_point: [row, column] ending coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, column]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str), error (str or None) and error_message (str or None).
        """
        key = normalize_algorithm_name(algorithm)
        if key is None:
            return self._error_result(
                f"unsupported algorithm '{algorithm}', expected one of: "
                + ", ".join(SUPPORTED_ALGORITHMS)
            )
        self.algorithm_name = key
        try:
            result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._error_result(str(exc), key)
        except Exception as exc:  # noqa: BLE001 - never crash callers
            return self._error_result(f"unexpected pathfinding error: {exc}", key)
        result["algorithm"] = key
        result["error"] = None
        result["error_message"] = None
        return result

    @staticmethod
    def _error_result(message, algorithm=None):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
            "error_message": message,
        }
