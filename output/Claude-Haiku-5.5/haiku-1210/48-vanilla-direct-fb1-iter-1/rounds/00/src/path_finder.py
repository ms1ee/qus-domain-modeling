"""Unified pathfinding interface over DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from common import make_result, normalize_point, point_to_list


class PathFinder:
    """Dispatches pathfinding requests to the requested algorithm."""

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self):
        self._solvers = {key: solver_cls() for key, solver_cls in self.SOLVERS.items()}

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with the chosen algorithm ("dfs", "bfs" or "astar").

        Returns:
            dict with found_solution, path, explored_nodes_count, path_length,
            search_time, error and algorithm.
        """
        key = algorithm.lower() if isinstance(algorithm, str) else None
        if key not in self._solvers:
            return make_result(
                False,
                [],
                0,
                0.0,
                error=f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar",
            )
        result = self._solvers[key].solve(maze_matrix, start_point, end_point)
        result["algorithm"] = key
        return result

    @staticmethod
    def verify_path(maze_matrix, path, start_point, end_point):
        """Check that a path is valid: correct endpoints, open cells, unit steps."""
        if not path:
            return False
        try:
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
        except ValueError:
            return False
        if [int(v) for v in path[0]] != point_to_list(start):
            return False
        if [int(v) for v in path[-1]] != point_to_list(end):
            return False
        shape = maze_matrix.shape
        previous = None
        for item in path:
            if len(item) != 2:
                return False
            row, col = int(item[0]), int(item[1])
            if not (0 <= row < shape[0] and 0 <= col < shape[1]):
                return False
            if maze_matrix[row, col] != 0:
                return False
            if previous is not None:
                if abs(row - previous[0]) + abs(col - previous[1]) != 1:
                    return False
            previous = (row, col)
        return True
