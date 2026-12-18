"""Pathfinding facade dispatching to DFS, BFS or A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Runs a named pathfinding algorithm on a maze."""

    def __init__(self):
        self.supported_algorithms = tuple(SOLVERS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the requested algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive).
            maze_matrix: numpy.ndarray (0 open, 1 wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns a dict with keys: success, error, algorithm, found_solution,
        path (list of [row, col]), explored_nodes_count, path_length (number
        of steps), search_time (seconds).
        Invalid inputs are reported via ``success`` / ``error``.
        """
        name = algorithm.lower().strip() if isinstance(algorithm, str) else None
        if name not in SOLVERS:
            return self._failure(
                algorithm, f"unsupported algorithm {algorithm!r}; "
                           "choose from dfs, bfs, astar")
        try:
            result = SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))
        except Exception as exc:  # defensive: never crash the caller
            return self._failure(name, f"unexpected error while solving: {exc}")
        result.update({"success": True, "error": None, "algorithm": name})
        return result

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
