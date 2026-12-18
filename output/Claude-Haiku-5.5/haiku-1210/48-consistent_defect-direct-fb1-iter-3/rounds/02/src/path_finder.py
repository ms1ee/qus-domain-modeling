"""Path-finding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import astar_solve
from algorithms.bfs_solver import bfs_solve
from algorithms.dfs_solver import dfs_solve


class PathFinder:
    """Solves mazes with a selected pathfinding algorithm."""

    ALGORITHMS = {
        "dfs": dfs_solve,
        "bfs": bfs_solve,
        "astar": astar_solve,
    }

    @classmethod
    def supported_algorithms(cls):
        """Return the list of supported algorithm names."""
        return list(cls.ALGORITHMS.keys())

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D maze (path = nonzero, wall = 0).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with found_solution (bool), path (list of [row, col] from start to end),
            explored_nodes_count, path_length (number of cells in path), search_time,
            algorithm, error (None on success, message on failure).
        """
        try:
            name = self._normalize(algorithm)
            result = self.ALGORITHMS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error_result(str(exc), algorithm)
        result["algorithm"] = name
        result["error"] = None
        return result

    @staticmethod
    def _normalize(algorithm):
        if not isinstance(algorithm, str):
            raise TypeError(f"algorithm must be a string, got {type(algorithm).__name__}")
        name = algorithm.strip().lower()
        if name not in PathFinder.ALGORITHMS:
            raise ValueError(
                f"unsupported pathfinding algorithm '{algorithm}'; choose from "
                f"{', '.join(PathFinder.ALGORITHMS)}"
            )
        return name

    @staticmethod
    def _error_result(message, algorithm):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm if isinstance(algorithm, str) else None,
            "error": message,
        }
