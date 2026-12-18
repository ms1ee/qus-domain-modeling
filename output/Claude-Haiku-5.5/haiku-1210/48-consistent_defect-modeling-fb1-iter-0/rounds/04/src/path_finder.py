"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from __future__ import annotations

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import build_result
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self) -> None:
        self.name = "PathFinder"
        self.start_point = None
        self.end_point = None
        self.last_result = None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze with 'dfs', 'bfs' or 'astar'.

        Returns a dict with keys: found_solution, path (end -> start),
        explored_nodes_count, path_length, search_time, visit_order, error,
        algorithm.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self.SOLVERS:
            result = build_result(
                False,
                [],
                0,
                0.0,
                str(algorithm),
                [],
                f"Unsupported pathfinding algorithm: {algorithm!r}. Use 'dfs', 'bfs' or 'astar'.",
            )
        else:
            result = self.SOLVERS[key]().solve(maze_matrix, start_point, end_point)
        self.start_point = start_point
        self.end_point = end_point
        self.last_result = result
        return result
