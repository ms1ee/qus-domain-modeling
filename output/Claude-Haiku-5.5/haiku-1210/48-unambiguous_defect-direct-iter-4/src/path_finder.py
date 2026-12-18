"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from typing import Any, Dict

import numpy as np

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.common import neighbors_of, validate_maze_array

SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


def normalize_algorithm(name: Any) -> str:
    """Normalise an algorithm name, e.g. 'A*' or 'a_star' -> 'astar'."""
    if not isinstance(name, str):
        raise ValueError("algorithm name must be a string")
    return (name.strip().lower().replace("*", "star")
            .replace("-", "").replace("_", "").replace(" ", ""))


class PathFinder:
    """Solve mazes with a selectable pathfinding algorithm."""

    @staticmethod
    def _error_result(algorithm: Any, message: str) -> Dict[str, Any]:
        return {
            "algorithm": algorithm, "found_solution": False, "path": [],
            "explored_nodes_count": 0, "path_length": -1, "search_time": 0.0,
            "error": message,
        }

    def solve(self, algorithm: str, maze_matrix: Any, start_point: Any,
              end_point: Any) -> Dict[str, Any]:
        """Solve the maze.

        Returns a dict with: found_solution (bool), path (list of [row, col]),
        explored_nodes_count, path_length (moves, -1 if none), search_time (seconds),
        algorithm and error (None on success).
        """
        try:
            name = normalize_algorithm(algorithm)
            if name not in SOLVERS:
                raise ValueError(f"unsupported algorithm '{algorithm}'; supported: dfs, bfs, astar")
        except ValueError as exc:
            return self._error_result(algorithm, str(exc))
        try:
            result = SOLVERS[name](maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error_result(name, str(exc))
        except Exception as exc:
            return self._error_result(name, f"unexpected solver failure: {exc}")
        result["algorithm"] = name
        result["error"] = None
        return result

    @staticmethod
    def is_valid_path(maze_matrix: Any, path: Any, start_point: Any, end_point: Any) -> bool:
        """Return True if ``path`` starts at start, ends at end, and moves only through open,
        4-adjacent cells."""
        try:
            grid = validate_maze_array(maze_matrix)
        except ValueError:
            return False
        if not path or not isinstance(path, (list, tuple)):
            return False
        try:
            nodes = [(int(p[0]), int(p[1])) for p in path]
        except (TypeError, ValueError, IndexError):
            return False
        if nodes[0] != (int(start_point[0]), int(start_point[1])):
            return False
        if nodes[-1] != (int(end_point[0]), int(end_point[1])):
            return False
        for node in nodes:
            if not (0 <= node[0] < grid.shape[0] and 0 <= node[1] < grid.shape[1]):
                return False
            if grid[node] != 0:
                return False
        for a, b in zip(nodes, nodes[1:]):
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1:
                return False
        return True
