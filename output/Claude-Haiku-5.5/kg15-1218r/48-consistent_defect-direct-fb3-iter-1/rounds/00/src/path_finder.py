"""Pathfinding facade that dispatches to the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Unified interface for maze pathfinding algorithms."""

    _SOLVERS = {
        "dfs": solve_dfs,
        "bfs": solve_bfs,
        "astar": solve_astar,
    }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D maze (0 = path, 1 = wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys success, error, found_solution, path,
            explored_nodes_count, path_length, search_time, algorithm and
            solver-specific extras. Errors are reported with success=False.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in SUPPORTED_SOLVERS:
            return self._error(algorithm, f"unsupported algorithm {algorithm!r}; "
                                          f"choose from {list(SUPPORTED_SOLVERS)}")
        try:
            result = self._SOLVERS[name](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error(name, str(exc))
        except Exception as exc:  # pragma: no cover - safety net
            return self._error(name, f"unexpected solver error: {exc}")
        result["success"] = True
        result["error"] = None
        return result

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
