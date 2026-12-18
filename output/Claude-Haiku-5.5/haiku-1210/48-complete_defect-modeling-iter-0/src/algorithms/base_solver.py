"""Shared infrastructure for pathfinding solvers."""
import time

from maze_validator import check_matrix_format, check_point

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def open_neighbors(maze, node):
    """Yield the open 4-neighbours of ``node`` (tuple of ints)."""
    r, c = node
    rows, cols = maze.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze[nr, nc] == 0:
            yield (nr, nc)


def reconstruct_path(parents, end):
    """Rebuild the start->end path from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def prepare_inputs(maze_matrix, start_point, end_point):
    """Validate solver inputs.

    Returns:
        (maze, start_tuple, end_tuple, error_message_or_None)
    """
    errors = check_matrix_format(maze_matrix)
    if errors:
        return None, None, None, errors[0]
    start, err = check_point(maze_matrix, start_point, "start_point")
    if err:
        return None, None, None, err
    end, err = check_point(maze_matrix, end_point, "end_point")
    if err:
        return None, None, None, err
    return maze_matrix, tuple(start), tuple(end), None


def failure_result(message):
    """Build a standard failed search result."""
    return {
        "found_solution": False,
        "path": [],
        "nodes_explored": 0,
        "search_time": 0.0,
        "path_length": 0,
        "error": message,
    }


class BaseSolver:
    """Template for solvers. Subclasses implement ``_search``."""

    algorithm_name = "base"

    def solve(self, maze_matrix, start_point, end_point):
        """Search for a path from start to end.

        Returns:
            dict with keys found_solution, path, nodes_explored, search_time,
            path_length and error.
        """
        maze, start, end, error = prepare_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return failure_result(error)

        began = time.perf_counter()
        try:
            found, path, explored = self._search(maze, start, end)
        except (ValueError, IndexError, TypeError) as exc:
            return failure_result(f"{self.algorithm_name} search failed: {exc}")
        elapsed = time.perf_counter() - began

        path_coords = [[int(r), int(c)] for r, c in path] if found else []
        return {
            "found_solution": bool(found),
            "path": path_coords,
            "nodes_explored": int(explored),
            "search_time": float(elapsed),
            "path_length": len(path_coords) - 1 if found else 0,
            "error": None,
        }

    def _search(self, maze, start, end):
        """Return (found, path_as_tuples, nodes_explored)."""
        raise NotImplementedError
