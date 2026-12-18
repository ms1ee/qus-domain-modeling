"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
SUPPORTED_ALGORITHMS = tuple(SOLVERS.keys())


def normalize_algorithm_name(name):
    """Map names such as 'A*', 'a_star' or 'DFS' to 'dfs', 'bfs' or 'astar'.

    Returns None when the name is not supported.
    """
    if not isinstance(name, str):
        return None
    key = (
        name.strip().lower()
        .replace("*", "star")
        .replace("-", "")
        .replace("_", "")
        .replace(" ", "")
    )
    return key if key in SOLVERS else None


class PathFinder:
    """Solves mazes with a named algorithm and returns a result dict."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze.

        algorithm: "dfs", "bfs" or "astar".
        Returns dict with found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm, error.
        """
        key = normalize_algorithm_name(algorithm)
        if key is None:
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": str(algorithm),
                "error": f"unsupported algorithm {algorithm!r}; supported: dfs, bfs, astar",
            }
        solver = SOLVERS[key]()
        try:
            return solver.solve(maze_matrix, start_point, end_point)
        except Exception as exc:  # keep the program running on unexpected failures
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": key,
                "error": f"unexpected error while solving: {exc}",
            }
