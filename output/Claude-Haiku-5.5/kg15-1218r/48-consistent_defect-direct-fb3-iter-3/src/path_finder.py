"""Pathfinding facade that dispatches to DFS, BFS and A* solvers."""

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import to_point
from algorithms.dfs_solver import solve_dfs
from maze_validator import MazeValidator

SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}
ALIASES = {"a*": "astar", "a_star": "astar"}


def is_valid_path(maze_matrix, path, start_point, end_point):
    """Check that a path lies on path cells, is continuous and joins start and end.

    Either endpoint order is accepted: DFS returns start-to-end while BFS and
    A* return end-to-start.
    """
    try:
        start = to_point(start_point, "start_point")
        end = to_point(end_point, "end_point")
    except ValueError:
        return False
    if not path:
        return False
    maze = np.asarray(maze_matrix)
    rows, cols = maze.shape
    nodes = []
    for item in path:
        try:
            node = to_point(item, "path node")
        except ValueError:
            return False
        r, c = node
        if not (0 <= r < rows and 0 <= c < cols) or maze[r, c] != 0:
            return False
        nodes.append(node)
    for a, b in zip(nodes, nodes[1:]):
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1:
            return False
    forward = nodes[0] == start and nodes[-1] == end
    backward = nodes[0] == end and nodes[-1] == start
    return forward or backward


class PathFinder:
    """Solve mazes with 'dfs', 'bfs' or 'astar'."""

    def __init__(self):
        self.validator = MazeValidator()

    @staticmethod
    def available_algorithms():
        """Return the supported algorithm names."""
        return list(SOLVERS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between start_point and end_point.

        Returns:
            dict with found_solution (bool), path (list of [row, col]),
            explored_nodes_count, path_length, search_time, path_valid,
            algorithm and error (None on success, message otherwise).
            Invalid inputs produce found_solution False and an error message.
        """
        if not isinstance(algorithm, str):
            return self._error("Algorithm name must be a string: 'dfs', 'bfs' or 'astar'")
        name = algorithm.strip().lower()
        name = ALIASES.get(name, name)
        if name not in SOLVERS:
            return self._error(
                f"Unsupported pathfinding algorithm {algorithm!r}; choose 'dfs', 'bfs' or 'astar'"
            )

        report = self.validator.validate(maze_matrix)
        if not report["valid"]:
            return self._error(report["error_message"], name)
        maze = np.asarray(maze_matrix)

        try:
            start = to_point(start_point, "start_point")
            end = to_point(end_point, "end_point")
        except ValueError as exc:
            return self._error(str(exc), name)

        rows, cols = maze.shape
        for label, point in (("start_point", start), ("end_point", end)):
            if not (0 <= point[0] < rows and 0 <= point[1] < cols):
                return self._error(
                    f"{label} {list(point)} is out of bounds for maze of shape {rows}x{cols}",
                    name,
                )
            if maze[point] != 0:
                return self._error(
                    f"{label} {list(point)} is a wall; it must be a path cell (value 0)",
                    name,
                )

        try:
            result = dict(SOLVERS[name](maze, start, end))
        except Exception as exc:  # keep the program running on unexpected solver failures
            return self._error(f"Solver '{name}' failed: {exc}", name)

        result["algorithm"] = name
        result["path_valid"] = (
            is_valid_path(maze, result["path"], start, end) if result["found_solution"] else False
        )
        result["error"] = None
        return result

    @staticmethod
    def _error(message, algorithm=None):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "path_valid": False,
            "algorithm": algorithm,
            "error": message,
        }
