"""Unified pathfinding facade over DFS, BFS and A* solvers."""
from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Dispatches pathfinding requests to the appropriate solver.

    Attributes:
        start_point: start of the last successful search.
        end_point: end of the last successful search.
        algorithm_name: normalized name of the last algorithm used.
    """

    def __init__(self):
        self.solvers = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
        self.start_point = None
        self.end_point = None
        self.algorithm_name = None

    @staticmethod
    def normalize_algorithm(name):
        """Return the canonical algorithm name ("dfs", "bfs", "astar") or None."""
        if not isinstance(name, str):
            return None
        key = (
            name.strip()
            .lower()
            .replace("*", "star")
            .replace("_", "")
            .replace("-", "")
            .replace(" ", "")
        )
        return key if key in ALGORITHMS else None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path with the named algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (also accepts "a*").
            maze_matrix: 2-D array, 0 = path and 1 = wall.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with success, error, algorithm, found_solution, path,
            explored_nodes_count, path_length and search_time.
        """
        key = self.normalize_algorithm(algorithm)
        if key is None:
            return self._failure(
                f"Unsupported pathfinding algorithm {algorithm!r}; use 'dfs', 'bfs' or 'astar'.",
                None,
            )
        solver = self.solvers[key]()
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._failure(str(exc), key)
        self.algorithm_name = key
        self.start_point = result["path"][0] if result["path"] else None
        self.end_point = result["path"][-1] if result["path"] else None
        result["success"] = True
        result["error"] = None
        result["algorithm"] = key
        return result

    @staticmethod
    def _failure(message, algorithm):
        return {
            "success": False,
            "error": message,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "visit_order": [],
        }
