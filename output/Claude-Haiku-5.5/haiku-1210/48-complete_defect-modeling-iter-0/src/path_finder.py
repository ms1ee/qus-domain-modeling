"""Unified pathfinding interface over DFS, BFS and A* solvers."""
from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver

SOLVER_CLASSES = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}


class PathFinder:
    """Dispatches pathfinding requests to the requested algorithm."""

    def __init__(self):
        self._solvers = {name: cls() for name, cls in SOLVER_CLASSES.items()}

    @staticmethod
    def available_algorithms():
        """Return the supported algorithm names."""
        return sorted(SOLVER_CLASSES)

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two [row, column] coordinates.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: numpy array of 0 (open) / 1 (wall).
            start_point: [row, col] start in matrix coordinates.
            end_point: [row, col] end in matrix coordinates.

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        name = algorithm.lower() if isinstance(algorithm, str) else None
        if name not in self._solvers:
            return {
                "found_solution": False,
                "path": [],
                "explored_nodes_count": 0,
                "path_length": 0,
                "search_time": 0.0,
                "algorithm": None,
                "error": f"unsupported algorithm {algorithm!r}; choose from {self.available_algorithms()}",
            }
        raw = self._solvers[name].solve(maze_matrix, start_point, end_point)
        return {
            "found_solution": raw["found_solution"],
            "path": raw["path"],
            "explored_nodes_count": raw["nodes_explored"],
            "path_length": raw["path_length"],
            "search_time": raw["search_time"],
            "algorithm": name,
            "error": raw["error"],
        }
