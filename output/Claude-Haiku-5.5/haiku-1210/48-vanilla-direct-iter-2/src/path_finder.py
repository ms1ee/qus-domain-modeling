"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from typing import Callable, Dict

from algorithms import astar_solver, bfs_solver, dfs_solver


class PathFinder:
    """Dispatch pathfinding requests to a named algorithm."""

    ALGORITHMS: Dict[str, Callable] = {
        "dfs": dfs_solver.solve,
        "bfs": bfs_solver.solve,
        "astar": astar_solver.solve,
    }

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze with the named algorithm ("dfs", "bfs" or "astar").

        Returns a dict with keys ``found_solution``, ``path``,
        ``explored_nodes_count``, ``path_length`` and ``search_time``, plus
        ``algorithm``, ``success`` and ``error``. Invalid input never raises;
        it is reported through ``success=False`` and ``error``.
        """
        if not isinstance(algorithm, str):
            return self._failure(str(algorithm), "algorithm must be a string")
        key = algorithm.strip().lower()
        solver = self.ALGORITHMS.get(key)
        if solver is None:
            return self._failure(
                key,
                f"unsupported algorithm '{algorithm}'; choose from {sorted(self.ALGORITHMS)}",
            )
        try:
            result = solver(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(key, str(exc))
        result["algorithm"] = key
        result["success"] = True
        result["error"] = None
        return result

    @staticmethod
    def _failure(algorithm: str, message: str) -> dict:
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "success": False,
            "error": message,
        }
