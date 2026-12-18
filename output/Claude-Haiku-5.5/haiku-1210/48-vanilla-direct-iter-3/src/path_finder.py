"""Unified pathfinding entry point."""

from algorithms.astar_solver import astar_solve
from algorithms.bfs_solver import bfs_solve
from algorithms.dfs_solver import dfs_solve

_ALIASES = {"dfs": "dfs", "bfs": "bfs", "astar": "astar", "a*": "astar", "a_star": "astar"}


class PathFinder:
    """Dispatches pathfinding requests to the DFS, BFS and A* solvers."""

    SOLVERS = {"dfs": dfs_solve, "bfs": bfs_solve, "astar": astar_solve}

    def supported_algorithms(self):
        """Return the list of supported algorithm names."""
        return list(self.SOLVERS.keys())

    def normalize_algorithm(self, algorithm):
        """Map a user-supplied algorithm name to a canonical key."""
        if not isinstance(algorithm, str):
            raise ValueError(
                f"algorithm must be a string, got {type(algorithm).__name__}"
            )
        key = _ALIASES.get(algorithm.strip().lower())
        if key is None:
            raise ValueError(
                f"unsupported pathfinding algorithm {algorithm!r}; "
                f"choose from {self.supported_algorithms()}"
            )
        return key

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the named algorithm.

        Returns:
            dict with keys found_solution, path, explored_nodes_count,
            path_length, search_time, algorithm and error (None on success).
        """
        try:
            key = self.normalize_algorithm(algorithm)
        except ValueError as exc:
            return self._failure(None, str(exc))
        try:
            result = self.SOLVERS[key](maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(key, str(exc))
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            return self._failure(key, f"unexpected error during {key} search: {exc}")
        result["error"] = None
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
