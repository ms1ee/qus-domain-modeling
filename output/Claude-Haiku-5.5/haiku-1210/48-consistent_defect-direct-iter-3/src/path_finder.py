"""Unified pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import make_result
from algorithms.dfs_solver import solve_dfs
from config import ALGORITHM_ALIASES, SUPPORTED_SOLVERS

_SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


def normalize_algorithm_name(name):
    """Return the canonical solver name ("dfs", "bfs", "astar") or None."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    return key if key in SUPPORTED_SOLVERS else None


class PathFinder:
    """Runs a named pathfinding algorithm on a maze."""

    SUPPORTED_ALGORITHMS = SUPPORTED_SOLVERS

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Returns:
            dict with found_solution, path (start->end list of [row, col]),
            explored_nodes_count, path_length, search_time, error and algorithm.
        """
        name = normalize_algorithm_name(algorithm)
        if name is None:
            return make_result(
                False,
                [],
                0,
                0,
                0.0,
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        try:
            result = _SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return make_result(False, [], 0, 0, 0.0, f"unexpected error in {name}: {exc}")
        result["algorithm"] = name
        return result
