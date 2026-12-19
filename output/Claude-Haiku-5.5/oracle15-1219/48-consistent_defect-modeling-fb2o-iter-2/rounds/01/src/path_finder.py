"""Pathfinding facade dispatching to DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


class PathFinder:
    """Solves mazes with a selected algorithm and returns plain dict results."""

    def __init__(self):
        self._solvers = {
            "dfs": DFSSolver(),
            "bfs": BFSSolver(),
            "astar": AStarSolver(),
        }

    @staticmethod
    def normalize_algorithm(name):
        """Map user names such as 'A*', 'a-star' or 'BFS' to a solver key."""
        if not isinstance(name, str):
            return None
        key = (
            name.strip().lower()
            .replace("*", "star")
            .replace("-", "")
            .replace("_", "")
            .replace(" ", "")
        )
        return key if key in ("dfs", "bfs", "astar") else None

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve a maze.

        Returns a dict with found_solution, path (end -> start), explored_nodes_count,
        path_length, search_time, algorithm and error.
        """
        key = self.normalize_algorithm(algorithm)
        if key is None:
            return {
                "algorithm": str(algorithm),
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "error": f"unsupported pathfinding algorithm {algorithm!r}; "
                         "choose 'dfs', 'bfs' or 'astar'",
            }
        result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        return {
            "algorithm": key,
            "found_solution": result.found,
            "path": result.path,
            "explored_nodes_count": result.nodes_explored,
            "path_length": result.path_length,
            "search_time": result.search_time,
            "error": result.error,
        }
