"""Unified pathfinding entry point."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from config import normalize_algorithm_name
from maze_validator import MazeValidator

_SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


class PathFinder:
    """Dispatches pathfinding requests to the DFS, BFS or A* solvers."""

    def __init__(self):
        self._validator = MazeValidator()

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Returns a dict with keys: success, error, algorithm, found_solution,
        path, explored_nodes_count, path_length, search_time.
        """
        try:
            name = normalize_algorithm_name(algorithm)
            if name not in _SOLVERS:
                return self._failure(
                    str(algorithm),
                    f"unsupported algorithm {algorithm!r}; choose from {sorted(_SOLVERS)}",
                )
            maze, errors = self._validator.check_format(maze_matrix)
            if errors:
                return self._failure(name, "; ".join(errors))
            start, err = self._validator.check_point(maze, start_point, "start_point")
            if err:
                return self._failure(name, err)
            end, err = self._validator.check_point(maze, end_point, "end_point")
            if err:
                return self._failure(name, err)
            result = _SOLVERS[name](maze, start, end)
            result.update({"success": True, "algorithm": name, "error": None})
            return result
        except Exception as exc:  # safety net: never crash the caller
            return self._failure(str(algorithm), f"unexpected error: {exc}")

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
