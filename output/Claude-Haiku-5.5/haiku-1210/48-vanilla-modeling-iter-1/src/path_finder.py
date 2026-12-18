"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches a search to the requested algorithm and normalizes errors."""

    ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.default_algorithm = "astar"
        self._solver_classes = {
            "dfs": DFSSolver,
            "bfs": BFSSolver,
            "astar": AStarSolver,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze.

        Returns a dict with keys: found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm, error.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self._solver_classes:
            return self._error_result(
                f"unsupported algorithm {algorithm!r}; expected one of {list(self.ALGORITHMS)}",
                None,
            )
        solver = self._solver_classes[name]()
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error_result(str(exc), name)
        except Exception as exc:  # last-resort guard so the program never crashes
            return self._error_result(f"search failed: {exc}", name)
        result["error"] = None
        result["algorithm"] = name
        return result

    @staticmethod
    def _error_result(message, algorithm):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "search_time": 0.0,
            "path_length": 0,
            "algorithm": algorithm,
            "error": message,
        }
