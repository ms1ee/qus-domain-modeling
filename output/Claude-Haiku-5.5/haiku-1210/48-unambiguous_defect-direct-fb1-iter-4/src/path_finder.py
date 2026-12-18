"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

import time

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import check_maze, normalize_algorithm, validate_endpoints
from config import SUPPORTED_SOLVERS


class PathFinder:
    """Run a pathfinding algorithm and report a uniform result dictionary."""

    def __init__(self):
        self._solvers = {
            "dfs": dfs_solver.solve,
            "bfs": bfs_solver.solve,
            "astar": astar_solver.solve,
        }

    @property
    def supported_algorithms(self):
        """Tuple of supported algorithm names."""
        return SUPPORTED_SOLVERS

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Returns a dict with keys:
          success (bool), found_solution (bool), path (list of [row, col]),
          explored_nodes_count (int), path_length (int, number of path cells),
          search_time (float seconds), algorithm (str), error (str or None).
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
            name = normalize_algorithm(algorithm, SUPPORTED_SOLVERS)
            maze = check_maze(maze_matrix)
            start, end = validate_endpoints(maze, start_point, end_point)
            began = time.perf_counter()
            path, explored = self._solvers[name](maze, start, end)
            elapsed = time.perf_counter() - began
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result
        except Exception as exc:  # defensive: never crash the caller
            result["error"] = f"unexpected pathfinding error: {exc}"
            return result

        result.update(
            success=True,
            algorithm=name,
            found_solution=bool(path),
            path=[[int(r), int(c)] for r, c in path],
            explored_nodes_count=int(explored),
            path_length=len(path),
            search_time=elapsed,
        )
        return result
