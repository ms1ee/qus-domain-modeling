"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import math
import statistics
import tracemalloc

import numpy as np

from config import DEFAULT_COMPARE_ALGORITHMS, DEFAULT_ITERATIONS, DIFFICULTY_LEVELS, DIFFICULTY_TOP_LABEL, PATH
from maze_validator import MazeValidator
from path_finder import PathFinder, normalize_solver_name
from utils.grid_utils import farthest_cell, parse_coordinate, parse_int, path_neighbors

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case; stores only the current stack and a visited map (low memory on tree mazes)",
    "bfs": "O(V); queue plus parent map covering the whole frontier",
    "astar": "O(V log V) time for the open heap; O(V) for g-score, parent and closed sets",
}

DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Benchmark the given algorithms on one maze.

        Returns a dict with keys: success, error, results (per algorithm
        timing/explored/path statistics), comparison, space_complexity,
        report (text), recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "results": {},
            "comparison": {},
            "space_complexity": {},
            "report": "",
            "recommendations": [],
        }
        try:
            verdict = self._validator.validate(maze_matrix, start_point, end_point)
            if not verdict["valid"]:
                raise ValueError(verdict["message"])
            maze = np.asarray(maze_matrix, dtype=np.int64)
            start = parse_coordinate(start_point, "start_point")
            end = parse_coordinate(end_point, "end_point")
            names = self._normalize_algorithms(algorithms)
            runs = parse_int(iterations, "iterations")
            if runs < 1:
                raise ValueError("iterations must be at least 1")

            for name in names:
                report["results"][name] = self._measure(name, maze, start, end, runs)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        results = report["results"]
        comparison = {
            "fastest": min(results, key=lambda n: results[n]["avg_time_ms"]),
            "fewest_explored": min(results, key=lambda n: results[n]["explored_nodes"]),
            "shortest_path": None,
            "shortest_path_length": None,
        }
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if found:
            shortest = min(r["path_length"] for r in found.values())
            comparison["shortest_path"] = [n for n, r in found.items() if r["path_length"] == shortest]
            comparison["shortest_path_length"] = shortest

        recommendations = self._build_recommendations(results)
        report["comparison"] = comparison
        report["space_complexity"] = {n: SPACE_COMPLEXITY[n] for n in results}
        report["recommendations"] = recommendations
        report["report"] = self._format_report(maze, start, end, results, recommendations)
        report["success"] = True
        return report

    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        Start is the first passable cell in row-major order; end is the cell
        farthest from it. Score = 100 * base * sqrt(10 / max(rows, cols)),
        where base blends path-length, branch-point and dead-end ratios; the
        size factor makes compact mazes with equal structure rate higher.
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "dimensions": None,
            "start_point": None,
            "end_point": None,
        }
        verdict = self._validator.validate(maze_matrix)
        if not verdict["valid"]:
            report["error"] = verdict["message"]
            return report

        maze = np.asarray(maze_matrix)
        open_positions = np.argwhere(maze == PATH)
        if open_positions.size == 0:
            report["error"] = "maze has no passable cells"
            return report

        open_cells = len(open_positions)
        start = (int(open_positions[0][0]), int(open_positions[0][1]))
        end, path_length = farthest_cell(maze, start)

        branch_points = 0
        dead_ends = 0
        for r, c in open_positions:
            degree = len(path_neighbors(maze, (int(r), int(c))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        rows, cols = maze.shape
        base = (0.5 * path_length + 0.25 * branch_points + 0.25 * dead_ends) / open_cells
        size_factor = math.sqrt(10.0 / max(rows, cols))
        score = round(min(100.0, 100.0 * base * size_factor), 2)

        report.update(
            success=True,
            complexity_score=score,
            difficulty=self._difficulty(score),
            path_length=path_length,
            branch_points=branch_points,
            dead_ends=dead_ends,
            open_cells=open_cells,
            dimensions=[rows, cols],
            start_point=[start[0], start[1]],
            end_point=[end[0], end[1]],
        )
        return report

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            algorithms = DEFAULT_COMPARE_ALGORITHMS
        elif isinstance(algorithms, str):
            algorithms = [algorithms]
        names = []
        for algorithm in algorithms:
            name = normalize_solver_name(algorithm)
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    def _measure(self, name, maze, start, end, runs):
        solutions = [self._finder.solve(name, maze, start, end) for _ in range(runs)]
        first = solutions[0]
        if first["error"]:
            raise ValueError(first["error"])
        times_ms = [s["search_time"] * 1000.0 for s in solutions]
        return {
            "found_solution": first["found_solution"],
            "avg_time_ms": statistics.mean(times_ms),
            "min_time_ms": min(times_ms),
            "max_time_ms": max(times_ms),
            "explored_nodes": first["explored_nodes_count"],
            "path_length": first["path_length"],
            "peak_memory_kb": self._peak_memory_kb(name, maze, start, end),
            "iterations": runs,
        }

    def _peak_memory_kb(self, name, maze, start, end):
        if tracemalloc.is_tracing():
            return None
        tracemalloc.start()
        try:
            self._finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        return round(peak / 1024.0, 3)

    @staticmethod
    def _build_recommendations(results):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return ["No algorithm found a path between the given points; check that start and end lie in the same connected region."]

        recs = []
        shortest = min(r["path_length"] for r in found.values())
        optimal = [DISPLAY_NAMES[n] for n, r in found.items() if r["path_length"] == shortest]
        recs.append(f"Shortest path length on this maze is {shortest}; {', '.join(optimal)} returned an optimal path.")

        if "bfs" in found or "astar" in found:
            recs.append("Use BFS or A* when the shortest path is required; BFS is the simplest guaranteed-shortest method.")

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            extra = found["dfs"]["path_length"] - shortest
            recs.append(
                f"DFS path is {extra} step(s) longer than optimal; use DFS only when any valid path suffices "
                "(e.g. single-path exploration or memory-constrained teaching demos)."
            )

        fastest = min(found, key=lambda n: found[n]["avg_time_ms"])
        recs.append(f"Fastest on this maze: {DISPLAY_NAMES[fastest]} (avg {found[fastest]['avg_time_ms']:.3f} ms).")

        least = min(found, key=lambda n: found[n]["explored_nodes"])
        recs.append(f"Fewest nodes explored: {DISPLAY_NAMES[least]} ({found[least]['explored_nodes']} nodes).")

        if "astar" in found and "bfs" in found and found["bfs"]["explored_nodes"] > 0:
            ratio = found["astar"]["explored_nodes"] / found["bfs"]["explored_nodes"]
            if ratio < 0.8:
                recs.append(
                    f"A* explored {ratio:.0%} of BFS's nodes; A* is well suited to larger or complex mazes with a known target."
                )
            else:
                recs.append(
                    f"A* explored {ratio:.0%} of BFS's nodes here; the heuristic gives little benefit on small, simple mazes, "
                    "so BFS is a sufficient choice."
                )

        with_memory = {n: r for n, r in found.items() if r["peak_memory_kb"] is not None}
        if with_memory:
            lowest = min(with_memory, key=lambda n: with_memory[n]["peak_memory_kb"])
            recs.append(
                f"Lowest peak memory: {DISPLAY_NAMES[lowest]} ({with_memory[lowest]['peak_memory_kb']} KB)."
            )
        return recs

    @staticmethod
    def _format_report(maze, start, end, results, recommendations):
        rows, cols = maze.shape
        lines = [
            f"Algorithm comparison on {rows}x{cols} maze, start={list(start)}, end={list(end)}",
            "",
            f"{'Algorithm':<10}{'Avg ms':>10}{'Min ms':>10}{'Max ms':>10}{'Explored':>10}{'PathLen':>10}{'Peak KB':>12}",
        ]
        for name, r in results.items():
            peak = "n/a" if r["peak_memory_kb"] is None else f"{r['peak_memory_kb']:.1f}"
            lines.append(
                f"{DISPLAY_NAMES[name]:<10}{r['avg_time_ms']:>10.3f}{r['min_time_ms']:>10.3f}"
                f"{r['max_time_ms']:>10.3f}{r['explored_nodes']:>10d}{r['path_length']:>10d}{peak:>12}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {text}" for text in recommendations)
        return "\n".join(lines)

    @staticmethod
    def _difficulty(score):
        for bound, label in DIFFICULTY_LEVELS:
            if score < bound:
                return label
        return DIFFICULTY_TOP_LABEL
