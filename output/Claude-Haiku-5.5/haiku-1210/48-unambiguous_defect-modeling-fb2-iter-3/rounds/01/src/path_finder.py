"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from utils.grid_utils import build_search_result

SOLVERS = {
    "dfs": DFSSolver,
    "bfs": BFSSolver,
    "astar": AStarSolver,
}
ALGORITHM_NAMES = tuple(SOLVERS.keys())

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
    "a star": "astar",
}


def normalize_algorithm_name(name):
    """Return the canonical algorithm name ("dfs", "bfs", "astar") or None if unknown."""
    if not isinstance(name, str):
        return None
    return ALGORITHM_ALIASES.get(name.strip().lower())


class PathFinder:
    """Dispatches pathfinding requests to the selected algorithm."""

    def __init__(self):
        self.name = "PathFinder"

    @staticmethod
    def available_algorithms():
        """Return the supported algorithm names."""
        return list(ALGORITHM_NAMES)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm.

        Args:
            algorithm: "dfs", "bfs" or "astar" (aliases such as "A*" are accepted).
            maze_matrix: 2D numeric matrix, 0 = path, 1 = wall.
            start_point: [row, column] start coordinate.
            end_point: [row, column] end coordinate.

        Returns:
            dict: found_solution, path, explored_nodes_count, path_length,
                  search_time, algorithm, error.
        """
        key = normalize_algorithm_name(algorithm)
        if key is None:
            result = build_search_result(
                False, [], 0, 0.0,
                f"unknown algorithm {algorithm!r}; choose from {list(ALGORITHM_NAMES)}",
            )
            result["algorithm"] = algorithm if isinstance(algorithm, str) else None
            return result
        try:
            result = SOLVERS[key]().solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            result = build_search_result(False, [], 0, 0.0, f"solver failure: {exc}")
        result["algorithm"] = key
        return result
