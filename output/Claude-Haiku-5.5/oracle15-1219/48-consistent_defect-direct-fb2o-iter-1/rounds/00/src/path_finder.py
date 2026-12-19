"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from config import SOLVER_ALGORITHMS, normalize_algorithm_name


class PathFinder:
    """Unified entry point for the maze pathfinding algorithms."""

    def __init__(self):
        self._solvers = {
            "dfs": dfs_solver.solve,
            "bfs": bfs_solver.solve,
            "astar": astar_solver.solve,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 0/1 maze matrix (0 = open, 1 = wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time and algorithm. Invalid inputs yield found_solution False
            together with an "error" message.
        """
        label = str(algorithm)
        try:
            name = normalize_algorithm_name(algorithm, SOLVER_ALGORITHMS)
            result = self._solvers[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(label, str(exc))
        result["algorithm"] = name
        return result

    @staticmethod
    def _failure(label, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": label,
            "error": message,
        }
