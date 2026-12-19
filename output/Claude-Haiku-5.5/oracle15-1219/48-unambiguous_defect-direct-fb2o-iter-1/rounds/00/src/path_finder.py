"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

import numpy as np

from algorithms import astar_solver, bfs_solver, dfs_solver
from maze_validator import check_endpoints, coerce_maze, normalize_algorithm
import config

SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


class PathFinder:
    """Front-end for all pathfinding algorithms."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two open cells.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2-D array with 0 = path, 1 = wall.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys:
                found_solution (bool), path (list of [row, col]),
                explored_nodes_count (int), path_length (int, number of nodes on path),
                search_time (float seconds), algorithm (str), success (bool), error (str or None).
        """
        result = {
            "success": False,
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": None,
        }
        try:
            name = normalize_algorithm(algorithm, config.SOLVING_ALGORITHMS)
            maze = coerce_maze(maze_matrix)
            start, end = check_endpoints(maze, start_point, end_point)
            solver_result = SOLVERS[name](maze, start, end)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        result.update(solver_result)
        result["algorithm"] = name
        result["success"] = True
        result["error"] = None
        return result
