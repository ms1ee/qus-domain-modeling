"""Pathfinding facade supporting DFS, BFS and A* solvers."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import check_point, normalize_maze
from algorithms.dfs_solver import DFSSolver


class PathFinder:
    """Solves mazes with a chosen algorithm and reports the results.

    Attributes:
        algorithm_name: name of the last algorithm used.
    """

    ALGORITHMS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self) -> None:
        self.algorithm_name: Optional[str] = None

    def solve(
        self,
        algorithm: str,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
    ) -> Dict[str, Any]:
        """Find a path between start_point and end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D matrix of 0 (open) and 1 (wall).
            start_point: [row, column] of an open cell.
            end_point: [row, column] of an open cell.

        Returns:
            dict with found_solution (bool), path (list of [row, column]),
            explored_nodes_count (int), path_length (int, number of cells on
            the path), search_time (float seconds), algorithm, error.
        """
        response: Dict[str, Any] = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": None,
            "error": None,
        }
        try:
            if not isinstance(algorithm, str) or algorithm.lower() not in self.ALGORITHMS:
                raise ValueError(
                    f"Unsupported search algorithm {algorithm!r}; "
                    f"choose from {tuple(self.ALGORITHMS)}"
                )
            name = algorithm.lower()
            maze = normalize_maze(maze_matrix)
            start = check_point(maze, start_point, "start_point")
            end = check_point(maze, end_point, "end_point")

            solver = self.ALGORITHMS[name]()
            result = solver.search(maze, start, end)
            self.algorithm_name = name
            response.update(
                found_solution=result.found,
                path=result.path,
                explored_nodes_count=result.nodes_explored,
                path_length=result.path_length,
                search_time=result.search_time,
                algorithm=name,
            )
        except ValueError as exc:
            response["error"] = str(exc)
        return response
