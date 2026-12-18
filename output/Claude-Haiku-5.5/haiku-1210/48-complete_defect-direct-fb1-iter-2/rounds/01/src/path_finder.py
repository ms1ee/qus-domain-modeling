"""Unified pathfinding facade dispatching to DFS, BFS and A* solvers."""

from typing import Any, Dict

from algorithms._common import failure_result
from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator


class PathFinder:
    """Entry point for solving mazes with a named algorithm."""

    def __init__(self) -> None:
        self._solvers = {
            "dfs": solve_dfs,
            "bfs": solve_bfs,
            "astar": solve_astar,
        }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive).
            maze_matrix: numpy.ndarray with 0 = open and 1 = wall.
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        if not isinstance(algorithm, str):
            return failure_result(str(algorithm), "algorithm must be a string: dfs, bfs or astar")
        name = algorithm.strip().lower()
        if name not in self._solvers:
            return failure_result(
                name, f"Unsupported algorithm '{algorithm}'. Supported: dfs, bfs, astar"
            )

        report = MazeValidator().validate(
            maze_matrix, start_point, end_point, require_connected=False
        )
        if not report["valid"]:
            return failure_result(name, report["message"])

        return self._solvers[name](maze_matrix, start_point, end_point)
