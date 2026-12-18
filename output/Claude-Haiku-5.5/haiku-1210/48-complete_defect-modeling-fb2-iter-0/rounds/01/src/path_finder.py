"""Pathfinding facade over the DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict

import numpy as np

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import to_coordinate
from algorithms.dfs_solver import DFSSolver
from maze_validator import MazeValidator


class PathFinder:
    """Solves mazes with a selectable algorithm ("dfs", "bfs", "astar").

    solve(...) returns a dict with keys:
        success (bool), error (str|None), algorithm (str),
        found_solution (bool), path (list of [row, col]),
        explored_nodes_count (int), path_length (int), search_time (float).
    path_length is the number of coordinates in the path (start and end included).
    """

    SUPPORTED = ("dfs", "bfs", "astar")

    def __init__(self, heuristic: str = "manhattan") -> None:
        self.maze_matrix = None
        self.start_point = None
        self.end_point = None
        self.validator = MazeValidator()
        self.solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(heuristic),
        }

    def solve(self, algorithm: str, maze_matrix, start_point, end_point) -> Dict[str, Any]:
        """Find a path from start_point to end_point."""
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self.solvers:
            return self._failure(name, f"Unknown pathfinding algorithm {algorithm!r}; choose from dfs, bfs, astar")
        if start_point is None or end_point is None:
            return self._failure(name, "start_point and end_point are required")

        validation = self.validator.validate(
            maze_matrix, start_point, end_point, check_reachability=False
        )
        if not validation["valid"]:
            return self._failure(name, "; ".join(validation["errors"]))

        try:
            start = to_coordinate(start_point, "start_point")
            end = to_coordinate(end_point, "end_point")
            maze = np.asarray(maze_matrix)
            result = self.solvers[name].solve(maze, start, end)
        except (ValueError, TypeError) as exc:
            return self._failure(name, str(exc))

        self.maze_matrix = maze
        self.start_point = list(start)
        self.end_point = list(end)
        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "found_solution": bool(result.found),
            "path": result.path,
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
        }

    @staticmethod
    def _failure(name, message: str) -> Dict[str, Any]:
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
