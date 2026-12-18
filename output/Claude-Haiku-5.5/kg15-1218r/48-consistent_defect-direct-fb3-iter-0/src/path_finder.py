"""Unified pathfinding interface for the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
}


class PathFinder:
    """Dispatches pathfinding requests to the matching solver."""

    SOLVERS = {
        "dfs": DFSSolver,
        "bfs": BFSSolver,
        "astar": AStarSolver,
    }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between start_point and end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D maze matrix (0 = path, 1 = wall).
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (None or message). Errors never raise.
        """
        key = None
        if isinstance(algorithm, str):
            key = _ALIASES.get(algorithm.strip().lower())
        if key is None:
            return self._error(
                f"unsupported pathfinding algorithm {algorithm!r}; "
                "expected one of dfs, bfs, astar",
                algorithm,
            )
        try:
            solver = self.SOLVERS[key]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc), key)
        except Exception as exc:  # defensive: the program must not crash
            return self._error(f"pathfinding failed: {exc}", key)

        result["algorithm"] = key
        result["error"] = None
        return result

    @staticmethod
    def _error(message, algorithm):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
