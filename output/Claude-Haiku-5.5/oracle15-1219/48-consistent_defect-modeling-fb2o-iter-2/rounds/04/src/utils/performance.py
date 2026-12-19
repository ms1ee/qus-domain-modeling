"""Algorithm performance comparison and maze complexity evaluation."""

import math
from collections import deque

import numpy as np

from maze_common import (
    PATH_VALUE,
    normalize_coordinate,
    open_neighbors,
    validate_maze_array,
)
from path_finder import LABELS, PathFinder

SPACE_COMPLEXITY = {
    "dfs": {"time": "O(V + E)", "space": "O(V): stack and parent map"},
    "bfs": {"time": "O(V + E)", "space": "O(V): queue and parent map"},
    "astar": {"time": "O(E log V)", "space": "O(V): open heap, g-score and parent map"},
}


def _failure(message):
    return {
        "success": False,
        "error": message,
        "time_statistics": {},
        "explored_nodes_comparison": {},
        "path_length_comparison": {},
        "space_complexity": {},
        "recommendations": [],
    }


def _check_iterations(iterations):
    if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
            or iterations < 1:
        raise ValueError("iterations must be a positive integer")
    return int(iterations)


def _normalize_algorithms(algorithms):
    if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) \
            or not algorithms:
        raise ValueError("algorithms must be a non-empty list of algorithm names")
    keys = []
    for name in algorithms:
        key = PathFinder.normalize_algorithm(name)
        if key is None:
            raise ValueError(f"unsupported algorithm {name!r}; choose from DFS, BFS, A*")
        if key not in keys:
            keys.append(key)
    return keys


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations=3):
        self.iterations = iterations

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm `iterations` times and build a comparison report.

        Returns a dict with time_statistics, explored_nodes_comparison,
        path_length_comparison, space_complexity and recommendations.
        """
        try:
            arr = validate_maze_array(maze_matrix)
            start = normalize_coordinate(start_point, "start_point")
            end = normalize_coordinate(end_point, "end_point")
            iterations = _check_iterations(iterations)
            keys = _normalize_algorithms(algorithms)
        except (TypeError, ValueError) as exc:
            return _failure(str(exc))
        if len(keys) < 2:
            return _failure("at least two different algorithms are required for comparison")

        finder = PathFinder()
        samples = {k: {"times": [], "explored": [], "lengths": []} for k in keys}
        for _ in range(iterations):
            for key in keys:
                res = finder.solve(key, arr, start, end)
                if not res["found_solution"]:
                    return _failure(res["error"] or f"{LABELS[key]} could not find a path")
                s = samples[key]
                s["times"].append(res["search_time"])
                s["explored"].append(res["explored_nodes_count"])
                s["lengths"].append(res["path_length"])

        summary = {}
        for key in keys:
            s = samples[key]
            summary[key] = {
                "mean_time": sum(s["times"]) / len(s["times"]),
                "min_time": min(s["times"]),
                "max_time": max(s["times"]),
                "mean_explored": sum(s["explored"]) / len(s["explored"]),
                "path_length": s["lengths"][0],
            }

        time_statistics = {
            LABELS[k]: {
                "mean_s": summary[k]["mean_time"],
                "min_s": summary[k]["min_time"],
                "max_s": summary[k]["max_time"],
                "iterations": iterations,
            }
            for k in keys
        }
        explored_cmp = {LABELS[k]: summary[k]["mean_explored"] for k in keys}
        length_cmp = {LABELS[k]: summary[k]["path_length"] for k in keys}
        space = {LABELS[k]: SPACE_COMPLEXITY[k] for k in keys}

        return {
            "success": True,
            "error": "",
            "time_statistics": time_statistics,
            "explored_nodes_comparison": explored_cmp,
            "path_length_comparison": length_cmp,
            "space_complexity": space,
            "recommendations": self._recommendations(summary),
        }

    @staticmethod
    def _recommendations(summary):
        recs = []
        fastest = min(summary, key=lambda k: summary[k]["mean_time"])
        recs.append(
            f"Fastest average search time: {LABELS[fastest]} "
            f"({summary[fastest]['mean_time']:.6f} s)."
        )
        shortest = min(v["path_length"] for v in summary.values())
        shortest_by = [LABELS[k] for k, v in summary.items() if v["path_length"] == shortest]
        recs.append(
            f"Shortest path length on this maze is {shortest} cells "
            f"(found by {', '.join(shortest_by)})."
        )
        if "bfs" in summary and "astar" in summary:
            bfs_explored = summary["bfs"]["mean_explored"]
            astar_explored = summary["astar"]["mean_explored"]
            if astar_explored < bfs_explored and bfs_explored > 0:
                reduction = (1 - astar_explored / bfs_explored) * 100
                recs.append(
                    f"A* explored {astar_explored:.1f} nodes on average versus "
                    f"{bfs_explored:.1f} for BFS ({reduction:.1f}% fewer) while "
                    "returning a path of the same length; prefer A* for large or "
                    "complex mazes with a known goal."
                )
            else:
                recs.append(
                    "A* did not reduce exploration on this maze; BFS is adequate and "
                    "simpler for small or open mazes."
                )
        if "bfs" in summary and summary["bfs"]["path_length"] == shortest:
            recs.append(
                "BFS guarantees the shortest path; use it when optimality is required "
                "in multi-path mazes."
            )
        if "dfs" in summary:
            dfs_len = summary["dfs"]["path_length"]
            if dfs_len > shortest:
                recs.append(
                    f"DFS path is {dfs_len - shortest} cells longer than the optimal path; "
                    "DFS suits single-path mazes where low memory use matters."
                )
            else:
                recs.append(
                    "DFS found an optimal-length path on this maze, but this is not "
                    "guaranteed in general."
                )
        return recs

    def evaluate_complexity(self, maze_matrix):
        """Evaluate a maze's complexity.

        The start is the first open cell in row-major order and the end is the
        open cell farthest from it. Branch points have 3+ open neighbours and
        dead ends have exactly one. The score is the junction density
        (branch + dead ends per open cell) scaled by 1000 and normalised by the
        square root of the maze area, so denser or smaller mazes score higher.

        Returns a dict with complexity_score, path_length (cells), branch_point_count,
        dead_end_count, difficulty_level, start_point and end_point.
        """
        try:
            arr = validate_maze_array(maze_matrix)
        except (TypeError, ValueError) as exc:
            return _failure(str(exc))

        grid = arr.tolist()
        height, width = arr.shape
        open_cells = [
            (r, c) for r in range(height) for c in range(width)
            if grid[r][c] == PATH_VALUE
        ]
        if not open_cells:
            return _failure("maze has no path cells")

        start = open_cells[0]
        dist = {start: 0}
        queue = deque([start])
        far = start
        while queue:
            cur = queue.popleft()
            if dist[cur] > dist[far]:
                far = cur
            for nb in open_neighbors(grid, cur):
                if nb not in dist:
                    dist[nb] = dist[cur] + 1
                    queue.append(nb)

        branch = 0
        dead = 0
        for cell in open_cells:
            degree = len(open_neighbors(grid, cell))
            if degree >= 3:
                branch += 1
            elif degree == 1:
                dead += 1

        density = (branch + dead) / len(open_cells)
        score = round(1000.0 * density / math.sqrt(height * width), 2)
        if score >= 20:
            difficulty = "Hard"
        elif score >= 10:
            difficulty = "Medium"
        else:
            difficulty = "Easy"

        return {
            "success": True,
            "error": "",
            "complexity_score": score,
            "path_length": dist[far] + 1,
            "branch_point_count": branch,
            "dead_end_count": dead,
            "difficulty_level": difficulty,
            "start_point": [start[0], start[1]],
            "end_point": [far[0], far[1]],
        }
