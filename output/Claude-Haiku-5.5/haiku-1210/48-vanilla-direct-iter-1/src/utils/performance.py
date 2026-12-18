"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from config import (
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    EXPERT_LABEL,
    PATH_VALUE,
)
from path_finder import PathFinder, normalize_algorithm_name
from utils.grid import bfs_distances, check_matrix, check_open_point, prepare_search, to_point

ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case for the visited map; the stack holds only the current path, O(depth)",
    "bfs": "O(V) for the queue and parent map; the frontier can be large",
    "astar": "O(V) for the open heap, closed set and g-score map",
}


def difficulty_level(score):
    """Map a complexity score to a difficulty label."""
    for limit, label in DIFFICULTY_THRESHOLDS:
        if score < limit:
            return label
    return EXPERT_LABEL


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "recommendations": [],
        }

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms,
                           iterations=DEFAULT_ITERATIONS):
        """Benchmark several pathfinding algorithms on one maze.

        Args:
            maze_matrix: 2D maze matrix.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of algorithm names ("dfs", "bfs", "astar").
            iterations: number of timed repetitions (>= 1).

        Returns:
            dict with success, error, results (per algorithm statistics including
            average/min/max time, explored nodes, path length, peak memory and
            space complexity), time_comparison, explored_comparison,
            path_length_comparison and recommendations (list[str]).
        """
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error(str(exc))
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of algorithm names")
        names = []
        for algo in algorithms:
            name = normalize_algorithm_name(algo)
            if name is None:
                return self._error(f"unsupported algorithm {algo!r}; choose from dfs, bfs, astar")
            if name not in names:
                names.append(name)
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._error("iterations must be a positive integer")
        iterations = int(iterations)

        results = {}
        for name in names:
            results[name] = self._benchmark(name, maze, start, end, iterations)

        return {
            "success": True,
            "error": None,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "iterations": iterations,
            "results": results,
            "time_comparison": {n: r["avg_search_time"] for n, r in results.items()},
            "explored_comparison": {n: r["avg_explored_nodes"] for n, r in results.items()},
            "path_length_comparison": {n: r["path_length"] for n, r in results.items()},
            "recommendations": self._recommend(results),
        }

    def _benchmark(self, name, maze, start, end, iterations):
        times = []
        explored = []
        first = None
        for _ in range(iterations):
            res = self._finder.solve(name, maze, list(start), list(end))
            times.append(res["search_time"])
            explored.append(res["explored_nodes_count"])
            if first is None:
                first = res

        # Separate pass for memory so tracing overhead does not distort timings.
        started_here = not tracemalloc.is_tracing()
        if started_here:
            tracemalloc.start()
        tracemalloc.reset_peak()
        try:
            self._finder.solve(name, maze, list(start), list(end))
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if started_here:
                tracemalloc.stop()

        return {
            "found_solution": bool(first["found_solution"]),
            "path_length": int(first["path_length"]),
            "avg_search_time": float(np.mean(times)),
            "min_search_time": float(np.min(times)),
            "max_search_time": float(np.max(times)),
            "avg_explored_nodes": float(np.mean(explored)),
            "peak_memory_bytes": int(peak),
            "space_complexity": SPACE_COMPLEXITY[name],
            "iterations": iterations,
        }

    @staticmethod
    def _recommend(results):
        recs = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return ["No algorithm found a path between the start and end points; "
                    "check the maze connectivity."]

        optimal_len = min(r["path_length"] for r in found.values())
        optimal = [n for n, r in found.items() if r["path_length"] == optimal_len]
        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        lightest = min(found, key=lambda n: found[n]["peak_memory_bytes"])

        recs.append(f"Shortest path length on this maze: {optimal_len} cells "
                    f"(achieved by {', '.join(ALGORITHM_LABELS[n] for n in optimal)}).")
        recs.append(f"Fastest on this maze: {ALGORITHM_LABELS[fastest]} "
                    f"(avg {found[fastest]['avg_search_time']:.6f} s).")
        recs.append(f"Lowest peak memory: {ALGORITHM_LABELS[lightest]}.")

        for n, r in found.items():
            if r["path_length"] > optimal_len:
                recs.append(
                    f"{ALGORITHM_LABELS[n]} returned a path of length {r['path_length']} instead of "
                    f"the optimal {optimal_len}; use BFS or A* when the shortest path is required."
                )

        if "bfs" in found and "astar" in found:
            b, a = found["bfs"], found["astar"]
            if b["avg_explored_nodes"] > 0:
                ratio = a["avg_explored_nodes"] / b["avg_explored_nodes"]
                if ratio < 0.8:
                    recs.append(
                        f"A* explored {ratio * 100:.0f}% of the nodes explored by BFS while finding an "
                        f"equally short path; prefer A* for large or complex mazes."
                    )
                else:
                    recs.append(
                        f"On this maze A* explored {ratio * 100:.0f}% of BFS's nodes; BFS (which "
                        f"guarantees the shortest path in multi-path mazes) is adequate here."
                    )

        if "dfs" in found:
            d = found["dfs"]
            if d["path_length"] > optimal_len:
                recs.append("DFS is memory-light and suitable when any single path is enough, "
                            "but it does not produce shortest paths.")
            else:
                recs.append("DFS found a shortest path on this maze by chance; this is not "
                            "guaranteed in general.")

        optimal_choice = min(optimal, key=lambda n: found[n]["avg_search_time"])
        recs.append(f"Recommended algorithm for shortest paths: {ALGORITHM_LABELS[optimal_choice]}. "
                    f"BFS suits multi-path mazes and A* suits complex, large mazes.")
        return recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        Complexity score = path_length + 0.5 * branch_points + 0.5 * dead_ends,
        where path_length is the A* optimal path length (cells), branch points
        are open cells with 3 or more open neighbours and dead ends are open
        cells with exactly one open neighbour.

        Args:
            maze_matrix: 2D maze matrix.
            start_point: Optional start; defaults to the first open cell.
            end_point: Optional end; defaults to the open cell farthest from start.

        Returns:
            dict with success, error, complexity_score, difficulty, path_length,
            branch_points, dead_ends, open_cells, wall_cells, shape, start_point, end_point.
        """
        try:
            maze = check_matrix(maze_matrix)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        open_mask = maze == PATH_VALUE
        if not open_mask.any():
            return {"success": False, "error": "maze has no open path cells"}

        try:
            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = check_open_point(maze, to_point(start_point, "start_point"), "start_point")
            if end_point is None:
                dist = bfs_distances(maze, start)
                flat = int(np.argmax(dist))
                er, ec = divmod(flat, maze.shape[1])
                end = (int(er), int(ec))
            else:
                end = check_open_point(maze, to_point(end_point, "end_point"), "end_point")
        except ValueError as exc:
            return {"success": False, "error": str(exc)}

        res = self._finder.solve("astar", maze, list(start), list(end))
        path_length = int(res["path_length"]) if res["found_solution"] else 0

        padded = np.pad(open_mask.astype(np.int64), 1, mode="constant", constant_values=0)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                  + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        score = round(path_length + 0.5 * branch_points + 0.5 * dead_ends, 2)
        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "difficulty": difficulty_level(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": int(np.count_nonzero(open_mask)),
            "wall_cells": int(np.count_nonzero(maze == 1)),
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
        }
