"""High-level pathfinding facade over the DFS, BFS and A* solvers."""

from algorithms import astar_solver, bfs_solver, dfs_solver

SOLVERS = {
    "dfs": dfs_solver.solve,
    "bfs": bfs_solver.solve,
    "astar": astar_solver.solve,
}

_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm(algorithm):
    """Return the canonical algorithm key ('dfs', 'bfs', 'astar') or None if unknown."""
    if not isinstance(algorithm, str):
        return None
    return _ALIASES.get(algorithm.strip().lower())


class PathFinder:
    """Runs a named pathfinding algorithm on a maze."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: uint8 maze (0 path, 1 wall).
            start_point: [row, column] start.
            end_point: [row, column] end.

        Returns:
            dict: found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str), error (str or None).
        """
        key = normalize_algorithm(algorithm)
        if key is None:
            return self._failure(
                None,
                f"unknown pathfinding algorithm {algorithm!r}; expected 'dfs', 'bfs' or 'astar'",
            )
        try:
            result = SOLVERS[key](maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(key, str(exc))
        result["algorithm"] = key
        result["error"] = None
        return result

    @staticmethod
    def _failure(algorithm, message):
        return {
            "algorithm": algorithm,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": message,
        }
