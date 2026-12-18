"""Unified pathfinding interface for the DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from maze_validator import MazeValidator, normalize_point


class PathFinder:
    """Dispatches pathfinding requests to the solver modules."""

    SOLVERS = {
        "dfs": dfs_solver.solve,
        "bfs": bfs_solver.solve,
        "astar": astar_solver.solve,
    }

    def __init__(self):
        self.validator = MazeValidator()

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two points.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D numpy array, 0 = path, 1 = wall.
            start_point: [row, col] start coordinates.
            end_point: [row, col] end coordinates.

        Returns:
            dict: ``success``, ``error``, ``algorithm``, ``found_solution``,
            ``path`` (list of [row, col] from end to start), ``explored_nodes_count``,
            ``path_length`` (number of cells), ``search_time`` (seconds),
            ``visited_order``. On failure ``success`` is False and ``error``
            describes the problem.
        """
        if not isinstance(algorithm, str) or algorithm.lower() not in self.SOLVERS:
            return self._error_result(
                f"unsupported algorithm {algorithm!r}; choose from {sorted(self.SOLVERS)}"
            )
        alg = algorithm.lower()

        errors = self.validator.check_format(maze_matrix)
        if not errors:
            errors += self.validator.check_point(maze_matrix, start_point, "start_point")
            errors += self.validator.check_point(maze_matrix, end_point, "end_point")
        if errors:
            return self._error_result("; ".join(errors), alg)

        start = normalize_point(start_point, "start_point")
        end = normalize_point(end_point, "end_point")
        try:
            result = self.SOLVERS[alg](maze_matrix, start, end)
        except Exception as exc:  # defensive: never crash the caller
            return self._error_result(f"{alg} search failed: {exc}", alg)

        result.update({"success": True, "error": None, "algorithm": alg})
        return result

    @staticmethod
    def _error_result(message, algorithm=None):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visited_order": [],
        }
