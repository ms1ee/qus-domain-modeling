"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import astar_search
from algorithms.bfs_solver import bfs_search
from algorithms.common import check_maze_array, check_point_on_maze, to_coord
from algorithms.dfs_solver import dfs_search


class PathFinder:
    """Solve mazes with a named algorithm and return a uniform result dict."""

    ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self._solvers = {
            "dfs": dfs_search,
            "bfs": bfs_search,
            "astar": astar_search,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy ndarray with 0 for paths and 1 for walls.
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int, number of steps),
            search_time (float seconds), algorithm (str) and error (str or None).
            Invalid input never raises; it is reported through the error key.
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self._solvers:
            return self._error_result(
                algorithm,
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        try:
            result = self._solvers[name](maze_matrix, start_point, end_point)
        except (ValueError, TypeError) as exc:
            return self._error_result(name, str(exc))
        result["error"] = None
        return result

    @staticmethod
    def _error_result(algorithm, message):
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }

    @staticmethod
    def verify_path(maze_matrix, path, start_point, end_point):
        """Check that a path is valid. Returns (is_valid, message).

        A valid path starts at start_point, ends at end_point, contains only
        path cells (0) inside the maze, and consecutive nodes are 4-adjacent.
        """
        try:
            maze = check_maze_array(maze_matrix)
            start = check_point_on_maze(maze, start_point, "start point")
            end = check_point_on_maze(maze, end_point, "end point")
            if not path:
                return False, "path is empty"
            coords = [to_coord(p, "path node") for p in path]
        except ValueError as exc:
            return False, str(exc)

        if coords[0] != start:
            return False, "path does not start at start point"
        if coords[-1] != end:
            return False, "path does not end at end point"
        rows, cols = maze.shape
        for node in coords:
            r, c = node
            if not (0 <= r < rows and 0 <= c < cols):
                return False, f"path node {list(node)} is out of bounds"
            if int(maze[r, c]) != 0:
                return False, f"path node {list(node)} is a wall"
        for a, b in zip(coords, coords[1:]):
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1:
                return False, f"path is discontinuous between {list(a)} and {list(b)}"
        return True, "path is valid"
