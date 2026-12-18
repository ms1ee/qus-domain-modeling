"""Unified pathfinding interface dispatching to DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Dict

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solve mazes with a named algorithm."""

    ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self) -> None:
        self.solvers: Dict[str, object] = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Solve the maze with algorithm ("dfs", "bfs" or "astar").

        Returns a dict with found_solution, path, explored_nodes_count,
        path_length, search_time, error and algorithm.
        """
        key = algorithm.strip().lower() if isinstance(algorithm, str) else None
        if key not in self.ALGORITHMS:
            return {
                "algorithm": algorithm,
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "error": f"Unsupported algorithm {algorithm!r}; choose from 'dfs', 'bfs', 'astar'",
            }
        try:
            result = self.solvers[key].solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return {
                "algorithm": key,
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "error": f"Solver failed: {exc}",
            }
        output = result.to_dict()
        output["algorithm"] = key
        return output
