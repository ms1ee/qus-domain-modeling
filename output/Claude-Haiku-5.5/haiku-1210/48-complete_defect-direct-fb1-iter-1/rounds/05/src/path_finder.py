"""Pathfinding facade dispatching to DFS, BFS or A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import build_result, normalize_algorithm_name
from algorithms.dfs_solver import solve_dfs

SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}


class PathFinder:
    """Solves mazes with a named algorithm.

    Coordinates are [row, col]. Maze convention: 0 = open, 1 = wall.
    Algorithm names are case-insensitive and accept forms such as "A*".
    """

    def available_algorithms(self):
        """Return the list of supported solver names."""
        return list(SOLVERS)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze.

        Returns a dict with keys found_solution (bool), path (list of [row, col]),
        explored_nodes_count (int), path_length (int, number of path coordinates),
        search_time (float seconds) and error (str or None).
        """
        name = normalize_algorithm_name(algorithm)
        if name not in SOLVERS:
            return build_result(
                False,
                [],
                0,
                0.0,
                f"unsupported search algorithm {algorithm!r}; choose from {sorted(SOLVERS)}",
            )
        try:
            return SOLVERS[name](maze_matrix, start_point, end_point)
        except Exception as exc:  # defensive: never crash the caller
            return build_result(False, [], 0, 0.0, f"search failed: {exc}")
