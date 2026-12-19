"""Unified pathfinding interface over DFS, BFS and A* solvers."""
from __future__ import annotations

from typing import Dict, Optional

from algorithms.astar_solver import AStarSolver
from algorithms.base import ensure_maze_array, parse_point
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solves mazes with a named algorithm and returns a plain dict result."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self) -> None:
        self.algorithm_name: Optional[str] = None

    def solve(self, algorithm, maze_matrix, start_point, end_point) -> dict:
        """Find a path from start_point to end_point.

        Returns:
            dict with keys: success, error, algorithm, found_solution (bool),
            path (list of [row, col]), explored_nodes_count, path_length
            (number of steps), search_time (seconds).
        """
        result: Dict[str, object] = {
            "success": False,
            "error": None,
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in self.SOLVERS:
                raise ValueError(
                    f"unsupported pathfinding algorithm {algorithm!r}; "
                    f"choose from {sorted(self.SOLVERS)}"
                )
            name = algorithm.lower()
            self.algorithm_name = name
            result["algorithm"] = name

            maze = ensure_maze_array(maze_matrix)
            start = parse_point(start_point, "start_point", maze.shape)
            end = parse_point(end_point, "end_point", maze.shape)
            if maze[start] != 0:
                raise ValueError(f"start_point {list(start)} is a wall")
            if maze[end] != 0:
                raise ValueError(f"end_point {list(end)} is a wall")

            search = self.SOLVERS[name]().solve(maze, start, end)
            result.update(search.to_dict())
            result["success"] = True
        except ValueError as exc:
            result["error"] = str(exc)
        return result
