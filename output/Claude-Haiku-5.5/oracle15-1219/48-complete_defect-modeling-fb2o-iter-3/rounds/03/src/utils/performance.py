"""Algorithm performance comparison and maze complexity evaluation."""

import numbers
from collections import deque

import numpy as np

from config import (
    PATH,
    SUPPORTED_SOLVERS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    DIFFICULTY_TOP_LABEL,
    normalize_algorithm_name,
)
from algorithms.common import coerce_maze, neighbors4
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare search algorithms and evaluate maze complexity."""

    def __init__(self, path_finder=None):
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: maze matrix (0/1).
            start_point: [row, column].
            end_point: [row, column].
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: number of repeated runs per algorithm (>= 1).

        Returns:
            dict with success, error, iterations, results (per algorithm
            statistics), report (text), recommendations (list[str]) and
            best_algorithm (str or None).
        """
        def failure(message):
            return {
                "success": False,
                "error": message,
                "iterations": 0,
                "results": {},
                "report": "",
                "recommendations": [],
                "best_algorithm": None,
            }

        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return failure("algorithms must be a non-empty list of algorithm names")
        if (isinstance(iterations, (bool, np.bool_))
                or not isinstance(iterations, numbers.Integral) or iterations < 1):
            return failure("iterations must be a positive integer")
        try:
            maze = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return failure(str(exc))

        names = []
        for algo in algorithms:
            name = normalize_algorithm_name(algo, SUPPORTED_SOLVERS)
            if name is None:
                return failure(f"unsupported algorithm {algo!r}; expected one of {SUPPORTED_SOLVERS}")
            if name not in names:
                names.append(name)

        runs = int(iterations)
        results = {}
        for name in names:
            times = []
            explored = []
            last = None
            for _ in range(runs):
                res = self.path_finder.solve(name, maze, start_point, end_point)
                if res.get("error"):
                    return failure(f"{name}: {res['error']}")
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                last = res
            results[name] = {
                "found_solution": bool(last["found_solution"]),
                "path_length": int(last["path_length"]),
                "avg_explored_nodes": float(sum(explored) / len(explored)),
                "avg_search_time": float(sum(times) / len(times)),
                "min_search_time": float(min(times)),
                "max_search_time": float(max(times)),
                "iterations": runs,
            }

        recommendations, best = self._recommend(results)
        report = self._format_report(results, maze.shape, runs)
        return {
            "success": True,
            "error": None,
            "iterations": runs,
            "results": results,
            "report": report,
            "recommendations": recommendations,
            "best_algorithm": best,
        }

    @staticmethod
    def _recommend(results):
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            return ["No algorithm found a path; check that start and end points are open and connected."], None

        shortest = min(v["path_length"] for v in found.values())
        optimal = [k for k, v in found.items() if v["path_length"] == shortest]
        fastest = min(found, key=lambda k: found[k]["avg_search_time"])
        fewest = min(found, key=lambda k: found[k]["avg_explored_nodes"])
        best = min(optimal, key=lambda k: found[k]["avg_search_time"])

        recs = [
            f"Shortest known path length is {shortest} steps; found by: {', '.join(optimal)}.",
            f"Fastest on this maze: {fastest} ({found[fastest]['avg_search_time']:.6f} s on average).",
            f"Fewest explored nodes: {fewest} ({found[fewest]['avg_explored_nodes']:.1f} nodes on average).",
        ]
        for name, stats in found.items():
            if stats["path_length"] > shortest:
                extra = stats["path_length"] - shortest
                recs.append(
                    f"{name} path is {extra} steps longer than optimal; "
                    f"use bfs or astar when the shortest path matters."
                )
        if "astar" in found and "bfs" in found and found["bfs"]["avg_explored_nodes"] > 0:
            ratio = found["astar"]["avg_explored_nodes"] / found["bfs"]["avg_explored_nodes"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")
            if ratio < 0.8 and "astar" in optimal:
                recs.append("A* is recommended for large or complex mazes: optimal path with fewer explored nodes.")
        if "dfs" in found and "dfs" not in optimal:
            recs.append("DFS is suitable for single-path scenarios with low memory usage.")
        if best is not None:
            recs.append(f"Recommended algorithm for this maze: {best}.")
        return recs, best

    @staticmethod
    def _format_report(results, shape, runs):
        lines = [
            f"Performance comparison on {shape[0]}x{shape[1]} maze ({runs} iteration(s))",
            f"{'algorithm':<10}{'found':<8}{'path_len':<10}{'explored':<12}{'avg_time(s)':<14}{'min_time(s)':<14}{'max_time(s)':<14}",
        ]
        for name, s in results.items():
            lines.append(
                f"{name:<10}{str(s['found_solution']):<8}{s['path_length']:<10}"
                f"{s['avg_explored_nodes']:<12.1f}{s['avg_search_time']:<14.6f}"
                f"{s['min_search_time']:<14.6f}{s['max_search_time']:<14.6f}"
            )
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        The start is the first open cell in row-major order; the end is the
        open cell farthest (in steps) from it.

        Returns:
            dict with success, error, complexity_score (0-100), path_length,
            branch_point_count (open cells with >= 3 open neighbours),
            dead_end_count (open cells with exactly 1 open neighbour),
            difficulty_level, open_cell_count, start_point, end_point.
        """
        def failure(message):
            return {
                "success": False,
                "error": message,
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": 0,
                "dead_end_count": 0,
                "difficulty_level": None,
                "open_cell_count": 0,
                "start_point": None,
                "end_point": None,
            }

        try:
            maze = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return failure(str(exc))

        mask = maze == PATH
        open_total = int(np.count_nonzero(mask))
        if open_total == 0:
            return failure("maze has no open cells")

        padded = np.pad(mask.astype(np.int64), 1)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch = int(np.count_nonzero(mask & (degree >= 3)))
        dead = int(np.count_nonzero(mask & (degree == 1)))

        first = np.argwhere(mask)[0]
        start = [int(first[0]), int(first[1])]
        distances = self._bfs_distances(mask.tolist(), (start[0], start[1]), maze.shape)
        far_cell = max(distances, key=distances.get)
        path_length = int(distances[far_cell])

        n = float(open_total)
        path_ratio = path_length / n
        branch_ratio = branch / n
        dead_ratio = dead / n
        score = 100.0 * (0.4 * min(1.0, path_ratio * 4)
                         + 0.3 * min(1.0, branch_ratio * 5)
                         + 0.3 * min(1.0, dead_ratio * 5))
        score = round(score, 2)
        difficulty = next(
            (label for limit, label in DIFFICULTY_THRESHOLDS if score < limit),
            DIFFICULTY_TOP_LABEL,
        )
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_point_count": branch,
            "dead_end_count": dead,
            "difficulty_level": difficulty,
            "open_cell_count": open_total,
            "start_point": start,
            "end_point": [int(far_cell[0]), int(far_cell[1])],
        }

    @staticmethod
    def _bfs_distances(grid, start, shape):
        distances = {start: 0}
        queue = deque([start])
        while queue:
            cur = queue.popleft()
            for nb in neighbors4(cur, shape):
                if grid[nb[0]][nb[1]] and nb not in distances:
                    distances[nb] = distances[cur] + 1
                    queue.append(nb)
        return distances
