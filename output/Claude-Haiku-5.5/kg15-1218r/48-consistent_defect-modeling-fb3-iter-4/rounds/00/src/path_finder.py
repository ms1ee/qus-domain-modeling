"""Pathfinding facade that dispatches to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import make_result
from algorithms.dfs_solver import DFSSolver

SOLVERS = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}


def normalize_algorithm_name(name):
    """Return the canonical key ("dfs", "bfs", "astar") or None if unknown."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace("*", "star")
    return key if key in SOLVERS else None


class PathFinder:
    """Solves mazes with a named algorithm and returns a uniform result dict."""

    SOLVERS = SOLVERS

    def __init__(self):
        self.algorithm_name = None
        self.heuristic_function = "manhattan"

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze.

        Args:
            algorithm: "dfs", "bfs" or "astar" (case-insensitive; "A*" is accepted).
            maze_matrix: 2-D integer matrix with 0 = path and 1 = wall.
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, error_message and algorithm.
        """
        key = normalize_algorithm_name(algorithm)
        if key is None:
            return make_result(
                [], 0, 0.0,
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
                algorithm=None)
        self.algorithm_name = key
        try:
            result = SOLVERS[key]().solve(maze_matrix, start_point, end_point)
        except ValueError as exc:
            result = make_result([], 0, 0.0, str(exc))
        result["algorithm"] = key
        return result
