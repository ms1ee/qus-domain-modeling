"""Unified path-finding interface dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


class PathFinder:
    """Solves mazes with a selected algorithm and reports uniform results."""

    def __init__(self, heuristic="manhattan"):
        self.heuristic = heuristic
        self.algorithm_name = None
        self.visited = None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D numeric matrix with 0 paths and 1 walls.
            start_point, end_point: [row, column] coordinates.

        Returns:
            dict with keys success, error, algorithm, found_solution (bool),
            path (list of [row, column]), explored_nodes_count (int),
            path_length (int, number of cells on the path), search_time (float).
        """
        name = algorithm.lower() if isinstance(algorithm, str) else str(algorithm)
        if name not in SUPPORTED_ALGORITHMS:
            return self._failure(
                name, f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar"
            )
        try:
            if name == "dfs":
                solver = DFSSolver()
            elif name == "bfs":
                solver = BFSSolver()
            else:
                solver = AStarSolver(heuristic=self.heuristic)
            result = solver.solve(maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._failure(name, str(exc))

        self.algorithm_name = name
        self.visited = solver.visited
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "found_solution": result["found"],
            "path": result["path"],
            "explored_nodes_count": result["nodes_explored"],
            "path_length": result["path_length"],
            "search_time": result["search_time"],
        }

    @staticmethod
    def _failure(name, message):
        return {
            "success": False,
            "error": message,
            "algorithm": name,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }
