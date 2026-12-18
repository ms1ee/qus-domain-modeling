"""Unified pathfinding interface over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import (
    failure_result,
    normalize_algorithm,
    normalize_point,
    validate_grid,
)
from algorithms.dfs_solver import solve_dfs
from config import SOLVER_ALGORITHMS

_SOLVERS = {
    "dfs": solve_dfs,
    "bfs": solve_bfs,
    "astar": solve_astar,
}


class PathFinder:
    """Dispatch pathfinding requests to the requested algorithm."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Solve the maze with 'dfs', 'bfs' or 'astar'.

        Returns a dict with found_solution, path, explored_nodes_count,
        path_length, search_time, error and algorithm.
        """
        try:
            name = normalize_algorithm(algorithm, SOLVER_ALGORITHMS)
        except (TypeError, ValueError) as exc:
            result = failure_result(str(exc))
            result["algorithm"] = None
            return result

        result = _SOLVERS[name](maze_matrix, start_point, end_point)
        result["algorithm"] = name
        return result

    @staticmethod
    def supported_algorithms():
        """Return the list of supported solver names."""
        return list(SOLVER_ALGORITHMS)

    def verify_path(self, maze_matrix, path, start_point, end_point):
        """Check that path is a valid walk from start to end on open cells."""
        try:
            grid = validate_grid(maze_matrix)
            start = normalize_point(start_point, grid.shape, "start_point")
            end = normalize_point(end_point, grid.shape, "end_point")
            cells = []
            for item in path or []:
                if len(item) != 2:
                    return False
                cells.append((int(item[0]), int(item[1])))
        except (TypeError, ValueError):
            return False

        if not cells or cells[0] != start or cells[-1] != end:
            return False

        rows, cols = grid.shape
        for row, col in cells:
            if not (0 <= row < rows and 0 <= col < cols) or grid[row, col] != 0:
                return False

        for (r1, c1), (r2, c2) in zip(cells, cells[1:]):
            if abs(r1 - r2) + abs(c1 - c2) != 1:
                return False
        return True
