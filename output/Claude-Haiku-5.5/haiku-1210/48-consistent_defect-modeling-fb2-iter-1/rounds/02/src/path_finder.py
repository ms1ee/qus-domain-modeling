"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

ALIASES = {"dfs": "dfs", "bfs": "bfs", "astar": "astar", "a*": "astar"}
SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    def __init__(self):
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with "dfs", "bfs" or "astar".

        Returns a dict with found_solution, path (list of [row, col] from
        start to end), explored_nodes_count, path_length, search_time,
        algorithm and error (None on success).
        """
        key = ALIASES.get(algorithm.lower(), None) if isinstance(algorithm, str) else None
        if key is None:
            return self._failure(
                algorithm,
                f"unsupported search algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        try:
            result = SOLVERS[key]().solve(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(key, str(exc))
        result["algorithm"] = key
        result["error"] = None
        self.last_result = result
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }
