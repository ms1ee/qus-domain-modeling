"""Unified pathfinding interface."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import SOLVER_ALGORITHMS
from maze_validator import MazeValidator


class PathFinder:
    """Dispatches pathfinding requests to DFS, BFS or A* solvers."""

    def __init__(self):
        self._validator = MazeValidator()
        self._solvers = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two coordinates.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D maze matrix of 0 (passage) and 1 (wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict: success, algorithm, found_solution (bool), path (list of
            [row, column]), explored_nodes_count, path_length, search_time,
            error (None or message).
        """
        name = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
        if name not in self._solvers:
            return self._failure(
                name,
                f"unsupported pathfinding algorithm {algorithm!r}; choose from {SOLVER_ALGORITHMS}",
            )
        if start_point is None or end_point is None:
            return self._failure(name, "start_point and end_point are required")

        validation = self._validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            return self._failure(name, validation["error_message"])

        try:
            raw = self._solvers[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))

        result = {"success": True, "algorithm": name, "error": None}
        result.update(raw)
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "success": False,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
