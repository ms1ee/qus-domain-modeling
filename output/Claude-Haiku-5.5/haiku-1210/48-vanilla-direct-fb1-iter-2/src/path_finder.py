"""Unified path-finding facade over the DFS, BFS and A* solvers."""

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import ensure_maze_array, normalize_point
from algorithms.dfs_solver import solve_dfs

SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}


def normalize_algorithm_name(name):
    """Normalise algorithm names such as 'A*', 'a_star' or ' BFS ' to 'astar'/'bfs'."""
    if name is None:
        return ""
    key = str(name).strip().lower()
    key = key.replace("*", "star").replace("-", "").replace("_", "").replace(" ", "")
    return key


class PathFinder:
    """Solve mazes with DFS, BFS or A* and return structured results."""

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path between two points.

        Args:
            algorithm: "dfs", "bfs" or "astar".
            maze_matrix: 2D maze with 0 = path and 1 = wall.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.

        Returns:
            dict with keys: success, error, algorithm, found_solution, path,
            explored_nodes_count, path_length (number of cells on the path),
            search_time (seconds). Errors never raise; they set success=False.
        """
        name = normalize_algorithm_name(algorithm)
        if name not in SOLVERS:
            return self._failure(name, f"unsupported algorithm '{algorithm}'; choose from dfs, bfs, astar")
        try:
            result = SOLVERS[name](maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(name, str(exc))
        except Exception as exc:  # pragma: no cover - defensive guard
            return self._failure(name, f"unexpected error during search: {exc}")
        result["success"] = True
        result["error"] = None
        result["algorithm"] = name
        return result

    @staticmethod
    def verify_path(maze_matrix, path, start_point, end_point):
        """Check that a path is valid.

        Verifies start/end correctness, that every node is an open cell inside
        the maze, and that consecutive nodes are 4-adjacent.

        Returns:
            tuple: (is_valid: bool, message: str)
        """
        try:
            maze = ensure_maze_array(maze_matrix)
            start = normalize_point(start_point, "start point")
            end = normalize_point(end_point, "end point")
        except ValueError as exc:
            return False, str(exc)
        if not path:
            return False, "path is empty"
        points = []
        for node in path:
            try:
                points.append(normalize_point(node, "path node"))
            except ValueError as exc:
                return False, str(exc)
        if points[0] != start:
            return False, "path does not start at the start point"
        if points[-1] != end:
            return False, "path does not end at the end point"
        rows, cols = maze.shape
        for i, (r, c) in enumerate(points):
            if not (0 <= r < rows and 0 <= c < cols):
                return False, f"path node {i} is out of bounds"
            if maze[r, c] != 0:
                return False, f"path node {i} is a wall"
            if i > 0:
                pr, pc = points[i - 1]
                if abs(r - pr) + abs(c - pc) != 1:
                    return False, f"path nodes {i - 1} and {i} are not adjacent"
        return True, "path is valid"

    @staticmethod
    def _failure(name, message):
        return {
            "success": False,
            "error": message,
            "algorithm": name,
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
        }
