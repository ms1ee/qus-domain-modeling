"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from config import (
    COMPLEXITY_EASY_THRESHOLD,
    COMPLEXITY_MEDIUM_THRESHOLD,
    DEFAULT_ITERATIONS,
    OPEN,
    SOLVER_ALGORITHMS,
    normalize_algorithm_name,
)
from path_finder import PathFinder
from utils.grid import as_maze_array, as_point, bfs_distances, require_binary

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case: explicit stack, parent map and visited nodes; usually low",
    "bfs": "O(V) worst case: FIFO queue, parent map and visited nodes",
    "astar": "O(V) worst case: open heap, g-score map and closed set; extra heap overhead",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Benchmark several algorithms on one maze.

        Args:
            maze_matrix: 0/1 maze matrix.
            start_point / end_point: [row, col] coordinates.
            algorithms: list of algorithm names (default: all solvers).
            iterations: number of timed repetitions per algorithm.

        Returns:
            dict with success, results (per algorithm), comparison,
            recommendations (list[str]) and report (str).
        """
        try:
            arr = as_maze_array(maze_matrix)
            require_binary(arr)
            start = as_point(start_point, arr.shape, "start_point")
            end = as_point(end_point, arr.shape, "end_point")
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            if algorithms is None:
                algorithms = list(SOLVER_ALGORITHMS)
            if isinstance(algorithms, str) or not algorithms:
                raise ValueError("algorithms must be a non-empty list of algorithm names")
            names = []
            for algo in algorithms:
                name = normalize_algorithm_name(algo, SOLVER_ALGORITHMS)
                if name not in names:
                    names.append(name)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "results": {},
                "comparison": {},
                "recommendations": [],
                "report": "",
            }

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                res = self._finder.solve(name, arr, start, end)
                if "error" in res:
                    return {
                        "success": False,
                        "error": res["error"],
                        "results": {},
                        "comparison": {},
                        "recommendations": [],
                        "report": "",
                    }
                times.append(res["search_time"])
                last = res
            peak = self._measure_peak(name, arr, start, end)
            results[name] = {
                "found_solution": last["found_solution"],
                "average_time": statistics.mean(times),
                "min_time": min(times),
                "max_time": max(times),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "peak_memory_bytes": peak,
                "space_complexity": SPACE_COMPLEXITY[name],
            }

        comparison = self._build_comparison(results)
        recommendations = self._recommend(results)
        report = self._format_report(results, recommendations)
        return {
            "success": True,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        The complexity score is the solution path length (in cells) as a
        percentage of all open cells. Branch points and dead ends are reported
        in the statistics but are not part of the score. Defaults: start is
        the first open cell (row-major) and end is the farthest reachable cell.

        Returns:
            dict with success, complexity_score, difficulty, statistics
            (path_length, branch_points, dead_ends, open_cells, maze_shape),
            start_point and end_point.
        """
        try:
            arr = as_maze_array(maze_matrix)
            require_binary(arr)
            open_mask = arr == OPEN
            if not open_mask.any():
                raise ValueError("maze has no open cells")
            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = [int(first[0]), int(first[1])]
            else:
                start = as_point(start_point, arr.shape, "start_point")
            if not open_mask[start[0], start[1]]:
                raise ValueError(f"start_point {start} is a wall")

            distances = bfs_distances(open_mask, start)
            if end_point is None:
                far = max(distances, key=distances.get)
                end = [int(far[0]), int(far[1])]
            else:
                end = as_point(end_point, arr.shape, "end_point")
                if not open_mask[end[0], end[1]]:
                    raise ValueError(f"end_point {end} is a wall")

            open_count = int(open_mask.sum())
            solvable = (end[0], end[1]) in distances
            path_length = distances[(end[0], end[1])] + 1 if solvable else 0

            pad = np.pad(open_mask.astype(np.int8), 1)
            neighbor_counts = (pad[:-2, 1:-1] + pad[2:, 1:-1]
                               + pad[1:-1, :-2] + pad[1:-1, 2:])
            branch_points = int(np.count_nonzero(open_mask & (neighbor_counts >= 3)))
            dead_ends = int(np.count_nonzero(open_mask & (neighbor_counts == 1)))

            score = round(100.0 * path_length / open_count, 2) if solvable else 0.0
            if not solvable:
                difficulty = "Unsolvable"
            elif score >= COMPLEXITY_EASY_THRESHOLD:
                difficulty = "Easy"
            elif score >= COMPLEXITY_MEDIUM_THRESHOLD:
                difficulty = "Medium"
            else:
                difficulty = "Hard"
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc)}

        return {
            "success": True,
            "complexity_score": score,
            "difficulty": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "maze_shape": [int(arr.shape[0]), int(arr.shape[1])],
            },
            "start_point": start,
            "end_point": end,
        }

    # ------------------------------------------------------------------ helpers
    def _measure_peak(self, name, arr, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        self._finder.solve(name, arr, start, end)
        peak = tracemalloc.get_traced_memory()[1] - base
        if not was_tracing:
            tracemalloc.stop()
        return max(0, int(peak))

    @staticmethod
    def _build_comparison(results):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        shortest = min((r["path_length"] for r in found.values()), default=None)
        return {
            "time_ranking": sorted(results, key=lambda n: results[n]["average_time"]),
            "explored_nodes": {n: r["explored_nodes_count"] for n, r in results.items()},
            "path_length": {n: r["path_length"] for n, r in results.items()},
            "shortest_path_length": shortest,
            "shortest_path_algorithms": [
                n for n, r in found.items() if r["path_length"] == shortest
            ],
        }

    @staticmethod
    def _recommend(results):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return ["No algorithm found a path; verify that start and end lie in the same connected region."]

        recs = []
        shortest = min(r["path_length"] for r in found.values())
        shortest_names = [n for n in found if found[n]["path_length"] == shortest]
        recs.append(
            f"Shortest path length {shortest} is achieved by {', '.join(shortest_names)}; "
            "use BFS or A* when optimality is required."
        )

        fastest = min(found, key=lambda n: found[n]["average_time"])
        recs.append(
            f"Fastest average search time on this maze: {fastest} "
            f"({found[fastest]['average_time']:.6f} s)."
        )

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            recs.append(
                f"DFS returned a longer path ({found['dfs']['path_length']} vs optimal {shortest}); "
                "DFS does not guarantee the shortest path. Use it when any valid path suffices "
                "and memory is limited."
            )

        if "bfs" in found and "astar" in found:
            b, a = found["bfs"], found["astar"]
            if b["explored_nodes_count"] > 0:
                ratio = a["explored_nodes_count"] / b["explored_nodes_count"]
                if ratio < 0.8:
                    recs.append(
                        f"A* explored {a['explored_nodes_count']} nodes versus BFS "
                        f"{b['explored_nodes_count']} ({ratio:.0%}); A* is recommended for larger "
                        "or complex mazes with a known target."
                    )
                else:
                    recs.append(
                        f"A* explored {ratio:.0%} of the nodes BFS explored on this maze; "
                        "for small or simple mazes BFS is sufficient and A* gains little."
                    )

        lowest_mem = min(found, key=lambda n: found[n]["peak_memory_bytes"])
        recs.append(f"Lowest measured peak memory: {lowest_mem}.")
        return recs

    @staticmethod
    def _format_report(results, recommendations):
        lines = [
            "Algorithm performance comparison",
            f"{'algorithm':<10}{'avg_time(s)':>14}{'explored':>12}{'path_len':>10}{'peak_mem(B)':>14}  found",
        ]
        for name, r in results.items():
            lines.append(
                f"{name:<10}{r['average_time']:>14.6f}{r['explored_nodes_count']:>12}"
                f"{r['path_length']:>10}{r['peak_memory_bytes']:>14}  {r['found_solution']}"
            )
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)
