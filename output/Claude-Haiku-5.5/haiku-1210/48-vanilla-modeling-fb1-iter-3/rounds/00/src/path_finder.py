"""Pathfinding facade that dispatches to DFS, BFS or A* solvers."""

from __future__ import annotations

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}


class PathFinder:
    """Solve mazes with a selected pathfinding algorithm."""

    def __init__(self):
        self.algorithm_name = None
        self.solver = None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Find a path between start_point and end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in SOLVERS:
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": str(algorithm),
                "error": f"unsupported algorithm {algorithm!r}; expected one of dfs, bfs, astar",
            }
        self.algorithm_name = name
        self.solver = SOLVERS[name]()
        try:
            return self.solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": name,
                "error": f"search failed: {exc}",
            }
