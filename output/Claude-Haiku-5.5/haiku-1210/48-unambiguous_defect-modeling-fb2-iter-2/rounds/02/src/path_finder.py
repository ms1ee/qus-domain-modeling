"""Unified pathfinding facade over DFS, BFS and A* solvers."""

from algorithms.dfs_solver import DFSSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.astar_solver import AStarSolver


class PathFinder:
    """Runs a named pathfinding algorithm on a maze.

    path_length is the number of coordinates in the returned path.
    Errors are reported in the returned dict instead of raising.
    """

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.algorithm_name = None
        self.visited = None
        self._solvers = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm.

        Returns dict with keys: success, algorithm, found_solution, path (list of
        [row, column]), explored_nodes_count, path_length, search_time, error.
        """
        name = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if name not in self.SUPPORTED_ALGORITHMS:
            return self._error(
                f"unsupported algorithm {algorithm!r}; expected one of 'dfs', 'bfs', 'astar'",
                name)
        solver = self._solvers[name]()
        try:
            result = solver.solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._error(str(exc), name)

        self.algorithm_name = name
        self.visited = result.get("visited")
        return {
            "success": True,
            "algorithm": name,
            "found_solution": result["found"],
            "path": result["path"],
            "explored_nodes_count": result["nodes_explored"],
            "path_length": result["path_length"],
            "search_time": result["search_time"],
            "error": None,
        }

    @staticmethod
    def _error(message, name=None):
        return {
            "success": False,
            "algorithm": name,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
