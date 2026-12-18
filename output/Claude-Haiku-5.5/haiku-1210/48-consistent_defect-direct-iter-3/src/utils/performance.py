"""Algorithm performance comparison and maze complexity evaluation."""

import numbers
import statistics
import tracemalloc

import numpy as np

from algorithms.bfs_solver import solve_bfs
from algorithms.common import PATH_VALUE, check_maze, count_open_neighbors
from config import (
    COMPLEXITY_THRESHOLDS,
    DEFAULT_COMPARISON_ALGORITHMS,
    DEFAULT_ITERATIONS,
)
from path_finder import PathFinder, normalize_algorithm_name


class PerformanceAnalyzer:
    """Compares solvers and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Benchmark pathfinding algorithms on one maze.

        Returns:
            dict with success, error, results (per algorithm), recommendations
            (list of str) and report (formatted text).
        """
        report = {"success": False, "error": None, "results": {},
                  "recommendations": [], "report": ""}
        if algorithms is None:
            algorithms = DEFAULT_COMPARISON_ALGORITHMS
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            report["error"] = "algorithms must be a non-empty list"
            return report
        if (isinstance(iterations, bool) or not isinstance(iterations, numbers.Integral)
                or iterations < 1):
            report["error"] = "iterations must be a positive integer"
            return report
        grid, errors = check_maze(maze_matrix)
        if errors:
            report["error"] = "; ".join(errors)
            return report

        names = []
        for algorithm in algorithms:
            name = normalize_algorithm_name(algorithm)
            if name is None:
                report["results"][str(algorithm)] = {
                    "found_solution": False,
                    "error": f"unsupported algorithm {algorithm!r}",
                }
            elif name not in names:
                names.append(name)

        for name in names:
            report["results"][name] = self._benchmark(
                name, maze_matrix, start_point, end_point, int(iterations)
            )

        successful = [n for n in names if report["results"][n].get("found_solution")]
        report["recommendations"] = build_recommendations(report["results"])
        report["report"] = format_report(report["results"], report["recommendations"])
        if successful:
            report["success"] = True
        else:
            first_error = next(
                (r.get("error") for r in report["results"].values() if r.get("error")),
                "no algorithm found a path",
            )
            report["error"] = first_error
        return report

    def _benchmark(self, name, maze_matrix, start_point, end_point, iterations):
        times = []
        first = None
        for _ in range(iterations):
            outcome = self._finder.solve(name, maze_matrix, start_point, end_point)
            if first is None:
                first = outcome
            times.append(outcome["search_time"])
        if not first["found_solution"]:
            return {"found_solution": False, "error": first["error"], "avg_time": None}
        peak = self._measure_peak(name, maze_matrix, start_point, end_point)
        return {
            "found_solution": True,
            "error": None,
            "avg_time": statistics.mean(times),
            "min_time": min(times),
            "max_time": max(times),
            "std_time": statistics.pstdev(times),
            "explored_nodes": first["explored_nodes_count"],
            "path_length": first["path_length"],
            "peak_memory_bytes": peak,
            "iterations": iterations,
        }

    def _measure_peak(self, name, maze_matrix, start_point, end_point):
        started_here = not tracemalloc.is_tracing()
        if started_here:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        try:
            self._finder.solve(name, maze_matrix, start_point, end_point)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if started_here:
                tracemalloc.stop()
        return int(peak)

    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        The start is the first path cell in row-major order and the end is the
        last one. Path length is the BFS shortest path between them. Branch
        points (>=3 open neighbours) and dead ends (exactly 1) are counted
        separately and are not part of the path length.

        Returns:
            dict with success, complexity_score, difficulty, path_length,
            branch_points, dead_ends, open_cells, start_point, end_point,
            path_found, maze_shape and error.
        """
        result = {"success": False, "error": None, "complexity_score": 0.0,
                  "difficulty": None, "path_length": 0, "branch_points": 0,
                  "dead_ends": 0, "open_cells": 0, "start_point": None,
                  "end_point": None, "path_found": False, "maze_shape": None}
        grid, errors = check_maze(maze_matrix)
        if errors:
            result["error"] = "; ".join(errors)
            return result
        result["maze_shape"] = [int(grid.shape[0]), int(grid.shape[1])]

        open_cells = np.argwhere(grid == PATH_VALUE)
        if open_cells.size == 0:
            result["error"] = "maze has no path cells"
            return result
        start = (int(open_cells[0][0]), int(open_cells[0][1]))
        end = (int(open_cells[-1][0]), int(open_cells[-1][1]))

        outcome = solve_bfs(grid, start, end)
        path_found = bool(outcome["found_solution"])
        path_length = outcome["path_length"] if path_found else 0

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            neighbours = count_open_neighbors(grid, int(row), int(col))
            if neighbours >= 3:
                branch_points += 1
            elif neighbours == 1:
                dead_ends += 1

        open_count = int(open_cells.shape[0])
        path_ratio = path_length / open_count
        junction_ratio = (branch_points + dead_ends) / open_count
        score = min(100.0, round(100.0 * (0.6 * path_ratio + 0.4 * junction_ratio), 2))

        if score < COMPLEXITY_THRESHOLDS[0]:
            difficulty = "Easy"
        elif score < COMPLEXITY_THRESHOLDS[1]:
            difficulty = "Medium"
        else:
            difficulty = "Hard"

        result.update(
            success=True,
            complexity_score=score,
            difficulty=difficulty,
            path_length=path_length,
            branch_points=branch_points,
            dead_ends=dead_ends,
            open_cells=open_count,
            start_point=[start[0], start[1]],
            end_point=[end[0], end[1]],
            path_found=path_found,
        )
        return result


def build_recommendations(results):
    """Produce algorithm recommendations from benchmark results."""
    ok = {name: r for name, r in results.items() if r.get("found_solution")}
    if not ok:
        return ["No algorithm found a path; verify that the start and end points are connected."]

    recs = []
    shortest = min(r["path_length"] for r in ok.values())
    optimal = sorted(n for n, r in ok.items() if r["path_length"] == shortest)
    recs.append(f"Shortest path length is {shortest}; optimal algorithm(s): {', '.join(optimal)}.")

    if "bfs" in ok:
        recs.append("BFS guarantees the shortest path; use it in multi-path mazes where optimality matters.")
    if "astar" in ok:
        recs.append("A* returns an optimal path like BFS while exploring fewer nodes; prefer it for large or complex mazes.")
    if "bfs" in ok and "astar" in ok and ok["bfs"]["explored_nodes"] > 0:
        ratio = ok["astar"]["explored_nodes"] / ok["bfs"]["explored_nodes"]
        recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS on this maze.")
    if "dfs" in ok:
        extra = ok["dfs"]["path_length"] - shortest
        if extra > 0:
            recs.append(f"DFS path is {extra} steps longer than optimal; use DFS for quick single-path discovery and low memory, not for shortest paths.")
        else:
            recs.append("DFS found an optimal path on this maze, but it is not guaranteed in general; prefer BFS or A* when optimality is required.")

    fastest = min(ok, key=lambda n: ok[n]["avg_time"])
    recs.append(f"Fastest on this maze: {fastest} (average {ok[fastest]['avg_time']:.6f} s).")
    fewest = min(ok, key=lambda n: ok[n]["explored_nodes"])
    recs.append(f"Fewest nodes explored: {fewest} ({ok[fewest]['explored_nodes']} nodes).")
    leanest = min(ok, key=lambda n: ok[n]["peak_memory_bytes"])
    recs.append(f"Lowest peak memory: {leanest} ({ok[leanest]['peak_memory_bytes'] / 1024:.2f} KB).")
    return recs


def format_report(results, recommendations):
    """Format a readable comparison report."""
    lines = [
        "Algorithm performance comparison",
        "-" * 68,
        f"{'algorithm':<10}{'avg time (s)':>16}{'explored':>12}{'path len':>12}{'peak mem (KB)':>18}",
    ]
    for name, r in results.items():
        if r.get("found_solution"):
            lines.append(
                f"{name:<10}{r['avg_time']:>16.6f}{r['explored_nodes']:>12}"
                f"{r['path_length']:>12}{r['peak_memory_bytes'] / 1024:>18.2f}"
            )
        else:
            lines.append(f"{name:<10} failed: {r.get('error')}")
    lines.append("")
    lines.append("Recommendations:")
    lines.extend(f"- {rec}" for rec in recommendations)
    return "\n".join(lines)
