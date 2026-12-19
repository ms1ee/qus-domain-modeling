"""Pathfinding facade delegating to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Unified entry point for maze solving algorithms."""

    ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.dfs_solver = DFSSolver()
        self.bfs_solver = BFSSolver()
        self.astar_solver = AStarSolver()

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy matrix (0 open, 1 wall).
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, column]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (None or a descriptive message).
        """
        result = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str):
                raise TypeError("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
            name = algorithm.strip().lower()
            if name == "dfs":
                solver = self.dfs_solver
            elif name == "bfs":
                solver = self.bfs_solver
            elif name == "astar":
                solver = self.astar_solver
            else:
                raise ValueError(f"unknown solving algorithm '{algorithm}'; use 'dfs', 'bfs' or 'astar'")
            outcome = solver.solve(maze_matrix, start_point, end_point)
            result.update(outcome)
            result["algorithm"] = name
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result
