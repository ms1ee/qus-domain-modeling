"""Unified pathfinding entry point dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Run a named pathfinding algorithm on a maze.

    Attributes:
        algorithm_name: the last algorithm executed.
        visited_matrix: visit/explored matrix from the last search.
    """

    SOLVER_CLASSES = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.algorithm_name = None
        self.visited_matrix = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the requested algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy.ndarray of 0 (open) and 1 (wall).
            start_point: [row, column] in matrix coordinates.
            end_point: [row, column] in matrix coordinates.

        Returns:
            dict with success, algorithm, found_solution, path (list of [row, col]),
            explored_nodes_count, path_length (number of cells in path) and
            search_time (seconds). On failure success is False and ``error`` is set.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.SOLVER_CLASSES:
            return self._error(
                f"Unsupported algorithm {algorithm!r}; choose from {SUPPORTED_SOLVERS}",
                algorithm,
            )
        solver = self.SOLVER_CLASSES[name]()
        try:
            raw = solver.solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc), name)

        self.algorithm_name = name
        self.visited_matrix = solver.visited
        result = dict(raw)
        result.update({"success": True, "algorithm": name})
        return result

    @staticmethod
    def _error(message, algorithm):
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
