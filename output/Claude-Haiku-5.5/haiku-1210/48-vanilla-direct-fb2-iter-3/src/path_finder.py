"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import normalize_algorithm_name


class PathFinder:
    """Dispatch pathfinding requests to the requested algorithm."""

    SOLVERS = {
        "dfs": solve_dfs,
        "bfs": solve_bfs,
        "astar": solve_astar,
    }

    @staticmethod
    def _error(algorithm, message):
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
        """Solve a maze with the named algorithm.

        Accepted names (case-insensitive): ``"dfs"``, ``"bfs"``, ``"astar"``,
        and aliases such as ``"A*"``.

        Returns a dict with ``success``, ``error``, ``found_solution``,
        ``path`` (list of ``[row, col]``), ``explored_nodes_count``,
        ``path_length`` and ``search_time`` (seconds). Invalid inputs yield
        ``success: False`` with an explanatory ``error`` message.
        """
        name = normalize_algorithm_name(algorithm)
        if name not in self.SOLVERS:
            return self._error(
                algorithm,
                f"unsupported pathfinding algorithm {algorithm!r}; "
                f"choose from {sorted(self.SOLVERS)} (aliases such as 'A*' are accepted)",
            )
        try:
            return self.SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error(name, str(exc))
