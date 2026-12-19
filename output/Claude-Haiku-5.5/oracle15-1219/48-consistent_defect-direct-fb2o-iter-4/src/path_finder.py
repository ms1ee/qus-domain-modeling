"""Path finding facade that dispatches to DFS, BFS or A* solvers."""

from algorithms.astar_solver import astar_solve
from algorithms.bfs_solver import bfs_solve
from algorithms.dfs_solver import dfs_solve


class PathFinder:
    """Solve mazes with a named algorithm and return a uniform result dict."""

    SOLVERS = {"dfs": dfs_solve, "bfs": bfs_solve, "astar": astar_solve}
    ALIASES = {"a*": "astar", "a_star": "astar"}

    @classmethod
    def resolve_algorithm(cls, algorithm):
        """Return the canonical algorithm name or raise ValueError/TypeError."""
        if not isinstance(algorithm, str):
            raise TypeError("algorithm must be a string: 'dfs', 'bfs' or 'astar'")
        name = algorithm.strip().lower()
        name = cls.ALIASES.get(name, name)
        if name not in cls.SOLVERS:
            raise ValueError(
                f"unsupported search algorithm '{algorithm}'; choose from dfs, bfs, astar"
            )
        return name

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Returns a dict with: found_solution (bool), path (start to end list of
        [row, col]), explored_nodes_count, path_length, search_time, algorithm,
        error (None on success or a descriptive message).
        """
        result = {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": None,
            "error": None,
        }
        try:
            name = self.resolve_algorithm(algorithm)
            output = self.SOLVERS[name](maze_matrix, start_point, end_point)
            result.update(output)
            result["algorithm"] = name
        except Exception as exc:  # keep the program running on bad input
            result["error"] = f"path finding failed: {exc}"
        return result
