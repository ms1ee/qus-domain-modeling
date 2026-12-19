"""Unified pathfinding facade that dispatches to DFS, BFS or A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Facade for solving mazes with a named algorithm."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self.algorithm_name = None

    def available_algorithms(self):
        """Return the list of supported algorithm names."""
        return list(self.SOLVERS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D numeric matrix where 0 is path and nonzero is wall.
            start_point: [row, col] starting coordinate.
            end_point: [row, col] ending coordinate.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time and algorithm (plus error when something is wrong).
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if key not in self.SOLVERS:
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": str(algorithm),
                "error": f"Unknown algorithm {algorithm!r}; choose from dfs, bfs, astar",
            }
        self.algorithm_name = key
        solver = self.SOLVERS[key]()
        result = solver.solve(maze_matrix, start_point, end_point)
        result["algorithm"] = key
        return result
