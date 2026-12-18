"""Unified pathfinding interface dispatching to DFS, BFS, or A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Runs a named pathfinding algorithm and returns a uniform result dict."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.start_point = None
        self.end_point = None
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm.

        Returns a dict with keys: success, found_solution, path,
        explored_nodes_count, path_length, search_time, algorithm, error.
        """
        if not isinstance(algorithm, str) or algorithm.lower() not in self.SOLVERS:
            return self._error(
                algorithm,
                f"unsupported search algorithm '{algorithm}'; choose from {SUPPORTED_ALGORITHMS}",
            )
        key = algorithm.lower()
        self.start_point = start_point
        self.end_point = end_point
        try:
            solver = self.SOLVERS[key]()
            result = solver.solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error(key, str(exc))
        except Exception as exc:  # last-resort guard so the caller never crashes
            return self._error(key, f"unexpected error during search: {exc}")

        output = result.to_dict()
        output["success"] = True
        output["algorithm"] = key
        output["error"] = None if result.found else result.message
        self.last_result = output
        return output

    @staticmethod
    def _error(algorithm, message):
        return {
            "success": False,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "message": message,
            "error": message,
        }
