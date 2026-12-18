"""Base class shared by all path solvers."""

import time

from .common import reconstruct_path, validate_search_inputs


class BaseSolver:
    """Template for search algorithms. Subclasses implement _search.

    solve() returns a dict with keys:
        found_solution (bool), path (list of [row, col]), explored_nodes_count (int),
        path_length (int, number of cells on the path including start and end),
        search_time (float seconds), algorithm (str), error (str or None).
    """

    algorithm_name = "base"

    def solve(self, maze_matrix, start_point, end_point):
        try:
            maze, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._result(False, [], 0, 0.0, str(exc))

        grid = maze.tolist()
        began = time.perf_counter()
        path, explored = self._search(grid, start, end)
        elapsed = time.perf_counter() - began

        if path is None:
            return self._result(False, [], explored, elapsed)
        return self._result(True, path, explored, elapsed)

    def _search(self, grid, start, end):
        """Return (path_as_tuples_or_None, explored_count). Implemented by subclasses."""
        raise NotImplementedError

    def _result(self, found, path, explored, search_time, error=None):
        return {
            "found_solution": bool(found),
            "path": [[int(r), int(c)] for r, c in path],
            "explored_nodes_count": int(explored),
            "path_length": len(path),
            "search_time": float(search_time),
            "algorithm": self.algorithm_name,
            "error": error,
        }
