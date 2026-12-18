"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver
from algorithms.grid import make_search_result

SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}


def normalize_algorithm_name(name):
    """Normalize an algorithm name such as 'A*' to 'astar'.

    Raises:
        TypeError / ValueError for unsupported names.
    """
    if not isinstance(name, str):
        raise TypeError("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
    key = name.strip().lower().replace("*", "star")
    if key not in SOLVERS:
        raise ValueError(f"unsupported algorithm '{name}'; choose from dfs, bfs, astar")
    return key


class PathFinder:
    """Runs a named pathfinding algorithm on a maze."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the requested algorithm.

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, algorithm and error (None on success).
        """
        try:
            key = normalize_algorithm_name(algorithm)
        except (TypeError, ValueError) as exc:
            result = make_search_result(False, [], 0, 0.0, str(exc))
            result["algorithm"] = algorithm
            return result
        try:
            result = SOLVERS[key](maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            result = make_search_result(False, [], 0, 0.0, str(exc))
        result["algorithm"] = key
        return result
