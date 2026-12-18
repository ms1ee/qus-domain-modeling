"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.dfs_solver import solve_dfs


class PathFinder:
    """Run a named pathfinding algorithm on a maze.

    Coordinates are [row, column] lists. Path value 0 = open, 1 = wall.
    """

    SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}
    ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}

    @classmethod
    def normalize_algorithm(cls, algorithm):
        """Return the canonical algorithm name ('dfs', 'bfs' or 'astar')."""
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
        key = algorithm.strip().lower()
        key = cls.ALIASES.get(key, key)
        if key not in cls.SOLVERS:
            raise ValueError(f"unsupported algorithm '{algorithm}'; choose dfs, bfs or astar")
        return key

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm.

        Returns:
            dict with keys: success, algorithm, found_solution, path,
            explored_nodes_count, path_length, search_time (seconds), error.
            On failure success is False and error describes the problem.
        """
        result = {
            "success": False,
            "algorithm": None,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "error": None,
        }
        try:
            name = self.normalize_algorithm(algorithm)
            result["algorithm"] = name
            outcome = self.SOLVERS[name](maze_matrix, start_point, end_point)
            result.update(outcome)
            result["success"] = True
        except Exception as exc:  # noqa: BLE001 - never crash the caller
            result["error"] = str(exc)
        return result
