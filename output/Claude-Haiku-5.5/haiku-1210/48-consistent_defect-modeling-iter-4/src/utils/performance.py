"""Performance comparison and maze complexity analysis."""

from collections import deque

import numpy as np

from config import (DEFAULT_ITERATIONS, NEIGHBOR_OFFSETS, PATH_VALUE, SUPPORTED_SOLVERS,
                    get_difficulty_level, normalize_algorithm_name)
from maze_validator import to_maze_array, invalid_values
from path_finder import PathFinder


def _farthest(grid, start):
    """BFS from start over open cells; return (farthest_cell, distance)."""
    rows = len(grid)
    cols = len(grid[0])
    dist = {start: 0}
    queue = deque([start])
    far, far_d = start, 0
    while queue:
        r, c = queue.popleft()
        d = dist[(r, c)]
        if d > far_d:
            far, far_d = (r, c), d
        for dr, dc in NEIGHBOR_OFFSETS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] and (nr, nc) not in dist:
                dist[(nr, nc)] = d + 1
                queue.append((nr, nc))
    return far, far_d


class PerformanceAnalyzer:
    """Compares solver performance and evaluates maze complexity."""

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.space_complexity = (
            "DFS: O(V) stack; BFS: O(V) queue; A*: O(V) priority queue with g-scores")
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None):
        """Run each algorithm repeatedly and build a comparison report.

        Returns:
            dict with success, time_statistics (mean/min/max/std in seconds per algorithm),
            explored_node_comparison (mean explored nodes), path_length_comparison,
            found_solution, space_complexity, recommendations (list[str]) and error.
        """
        n_iter = self.iterations if iterations is None else iterations
        if isinstance(n_iter, bool) or not isinstance(n_iter, int) or n_iter < 1:
            return self._error("iterations must be a positive integer")

        try:
            arr = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        requested = list(SUPPORTED_SOLVERS) if algorithms is None else list(algorithms)
        if not requested:
            return self._error("no algorithms specified for comparison")
        names = []
        for item in requested:
            name = normalize_algorithm_name(item, SUPPORTED_SOLVERS)
            if name is None:
                return self._error(f"unsupported algorithm: {item!r}")
            if name not in names:
                names.append(name)

        time_stats = {}
        explored_cmp = {}
        length_cmp = {}
        found_cmp = {}
        complexity = {}

        for name in names:
            times = []
            explored = []
            first = None
            for _ in range(n_iter):
                result = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if result.get("error"):
                    return self._error(result["error"])
                if first is None:
                    first = result
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
            time_arr = np.asarray(times, dtype=float)
            time_stats[name] = {
                "mean": float(time_arr.mean()),
                "min": float(time_arr.min()),
                "max": float(time_arr.max()),
                "std": float(time_arr.std()),
            }
            explored_cmp[name] = float(np.mean(explored))
            length_cmp[name] = int(first["path_length"])
            found_cmp[name] = bool(first["found_solution"])
            complexity[name] = first["space_complexity"]

        recommendations = self._build_recommendations(
            names, time_stats, explored_cmp, length_cmp, found_cmp, arr.shape)

        return {
            "success": True,
            "algorithms": names,
            "iterations": n_iter,
            "time_statistics": time_stats,
            "explored_node_comparison": explored_cmp,
            "path_length_comparison": length_cmp,
            "found_solution": found_cmp,
            "space_complexity": complexity,
            "recommendations": recommendations,
            "error": None,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate a maze's complexity.

        The path length is the longest shortest-path distance between open cells
        (the diameter of the open region). The complexity score is
        100 * path_length / total_cells. Branch points (3+ open neighbours) and
        dead ends (1 open neighbour) are reported separately and not included
        in the score.

        Returns:
            dict with success, complexity_score, path_length, branch_point_count,
            dead_end_count, difficulty_level, rows, columns, open_cell_count, error.
        """
        try:
            arr = to_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._complexity_error(str(exc))
        bad = invalid_values(arr)
        if bad:
            return self._complexity_error(f"maze matrix contains values other than 0 and 1: {bad}")

        rows, cols = arr.shape
        open_mask = arr == PATH_VALUE
        grid = open_mask.tolist()
        open_cells = [(int(r), int(c)) for r, c in np.argwhere(open_mask)]
        if not open_cells:
            return self._complexity_error("maze has no open path cells")

        branch = 0
        dead = 0
        for r, c in open_cells:
            degree = 0
            for dr, dc in NEIGHBOR_OFFSETS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
                    degree += 1
            if degree == 1:
                dead += 1
            elif degree >= 3:
                branch += 1

        far, _ = _farthest(grid, open_cells[0])
        _, length = _farthest(grid, far)
        total = rows * cols
        score = round(100.0 * length / total, 2)

        return {
            "success": True,
            "complexity_score": float(score),
            "path_length": int(length),
            "branch_point_count": int(branch),
            "dead_end_count": int(dead),
            "difficulty_level": get_difficulty_level(score),
            "rows": int(rows),
            "columns": int(cols),
            "open_cell_count": len(open_cells),
            "error": None,
        }

    def _build_recommendations(self, names, time_stats, explored_cmp, length_cmp,
                               found_cmp, shape):
        found = [n for n in names if found_cmp[n]]
        if not found:
            return [
                "No algorithm found a path between the given start and end points; "
                "verify that both points are open cells connected in the maze."
            ]

        recs = []
        fastest = min(found, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Fastest average search time: {fastest.upper()} "
            f"({time_stats[fastest]['mean']:.6f} s).")

        least = min(found, key=lambda n: explored_cmp[n])
        recs.append(
            f"Fewest nodes explored: {least.upper()} "
            f"(average {explored_cmp[least]:.1f} nodes).")

        shortest_len = min(length_cmp[n] for n in found)
        shortest = [n for n in found if length_cmp[n] == shortest_len]
        recs.append(
            f"Shortest path length is {shortest_len} steps, found by "
            f"{', '.join(n.upper() for n in shortest)}.")

        if "bfs" in found and "astar" in found and length_cmp["bfs"] == length_cmp["astar"]:
            bfs_ex = explored_cmp["bfs"]
            astar_ex = explored_cmp["astar"]
            if bfs_ex > 0 and astar_ex < bfs_ex:
                saving = 100.0 * (bfs_ex - astar_ex) / bfs_ex
                recs.append(
                    f"A* matched BFS's optimal length while exploring {saving:.1f}% fewer "
                    "nodes; prefer A* for single shortest-path queries, especially on "
                    "larger mazes.")
            else:
                recs.append(
                    "BFS and A* produced equally optimal paths with similar exploration; "
                    "BFS is simpler and is well suited to multi-path mazes.")

        if "dfs" in found and shortest_len > 0 and length_cmp["dfs"] > shortest_len:
            extra = length_cmp["dfs"] - shortest_len
            recs.append(
                f"DFS path is {extra} steps longer than the optimal path; use BFS or A* when "
                "shortest paths matter. DFS suits quickly finding any single path with low "
                "memory use.")

        if "astar" in found and shape[0] * shape[1] <= 400:
            recs.append(
                "A* is well suited to small, simple mazes; on large or highly branched "
                "mazes its advantage depends on the heuristic's accuracy.")

        return recs

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "space_complexity": {},
            "recommendations": [],
            "error": message,
        }

    @staticmethod
    def _complexity_error(message):
        return {
            "success": False,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "difficulty_level": "",
            "rows": 0,
            "columns": 0,
            "open_cell_count": 0,
            "error": message,
        }
