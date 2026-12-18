"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from algorithms.bfs_solver import BFSSolver
from config import (
    DEFAULT_COMPARE_ALGORITHMS,
    DEFAULT_DIFFICULTY,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    DIRECTIONS,
    PATH_VALUE,
    SUPPORTED_SOLVERS,
)
from maze_validator import MazeValidator
from path_finder import PathFinder

TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V) with a consistent Manhattan heuristic",
}
SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case; stack holds only the current branch in tree mazes, plus parent map",
    "bfs": "O(V): queue frontier of up to O(width) nodes plus parent map",
    "astar": "O(V): open heap plus g-score and parent maps",
}


def build_recommendations(results):
    """Generate algorithm recommendations from measured performance data."""
    found = {name: r for name, r in results.items() if r["found_solution"]}
    if not found:
        return [
            "No algorithm found a path; verify that start and end points are open "
            "and connected in the maze."
        ]

    recs = []
    fastest = min(found, key=lambda n: found[n]["avg_search_time"])
    recs.append(
        f"Fastest on this maze: {fastest} "
        f"(average {found[fastest]['avg_search_time']:.6f} s)."
    )
    fewest = min(found, key=lambda n: found[n]["explored_nodes"])
    recs.append(
        f"Fewest nodes explored: {fewest} ({found[fewest]['explored_nodes']} nodes)."
    )

    shortest = min(found[n]["path_length"] for n in found)
    if "bfs" in found and "astar" in found:
        bfs, astar = found["bfs"], found["astar"]
        if bfs["path_length"] == astar["path_length"]:
            if astar["explored_nodes"] < bfs["explored_nodes"]:
                saving = 100.0 * (1 - astar["explored_nodes"] / bfs["explored_nodes"])
                recs.append(
                    f"A* finds an optimal path of length {astar['path_length']} while exploring "
                    f"{saving:.1f}% fewer nodes than BFS; prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    "On this maze A* explores no fewer nodes than BFS; BFS is simple and "
                    "sufficient for finding the shortest path."
                )
        else:
            recs.append("BFS and A* returned paths of different lengths; check the maze data.")

    if "dfs" in found:
        if found["dfs"]["path_length"] > shortest:
            recs.append(
                f"DFS returned a longer path ({found['dfs']['path_length']} vs shortest "
                f"{shortest}); use DFS only when any valid path is enough and memory is limited."
            )
        else:
            recs.append(
                "DFS found a shortest path on this maze, but it does not guarantee this in "
                "general; prefer BFS or A* when the shortest path is required."
            )

    recs.append(
        "BFS suits multi-path mazes where the shortest path must be guaranteed; "
        "A* suits larger, more complex mazes where search efficiency matters."
    )
    return recs


def format_report(comparison):
    """Render a comparison result dictionary as a readable text report."""
    if not comparison.get("success"):
        return f"Comparison failed: {comparison.get('error')}"
    lines = [
        f"{'Algorithm':<10}{'Avg time (s)':<16}{'Explored':<12}{'Path length':<14}"
        f"{'Peak mem (KB)':<14}"
    ]
    for name in comparison["algorithms"]:
        r = comparison["results"][name]
        lines.append(
            f"{name:<10}{r['avg_search_time']:<16.6f}{r['explored_nodes']:<12}"
            f"{r['path_length']:<14}{r['peak_memory_bytes'] / 1024:<14.1f}"
        )
    lines.append("")
    lines.append("Recommendations:")
    lines.extend(f"- {rec}" for rec in comparison["recommendations"])
    return "\n".join(lines)


class PerformanceAnalyzer:
    """Compares search algorithms and evaluates maze complexity."""

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations
        self.path_finder = PathFinder()
        self.complexity = ComplexityEvaluator()

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Benchmark the selected search algorithms on one maze.

        Returns a dict with per-algorithm results, comparison tables,
        space/time complexity notes and recommendations.
        """
        if algorithms is None:
            algorithms = list(DEFAULT_COMPARE_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if iterations is None:
            iterations = self.iterations
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._failure("iterations must be a positive integer")

        names = []
        for algorithm in algorithms:
            key = algorithm.lower() if isinstance(algorithm, str) else ""
            if key == "a*":
                key = "astar"
            if key not in SUPPORTED_SOLVERS:
                return self._failure(f"unsupported algorithm {algorithm!r}")
            if key not in names:
                names.append(key)
        if not names:
            return self._failure("at least one algorithm is required")

        results = {}
        for name in names:
            times = []
            first = None
            for _ in range(int(iterations)):
                res = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if res["error"] is not None:
                    return self._failure(f"{name}: {res['error']}")
                times.append(res["search_time"])
                if first is None:
                    first = res
            tracemalloc.start()
            try:
                self.path_finder.solve(name, maze_matrix, start_point, end_point)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            results[name] = {
                "found_solution": first["found_solution"],
                "avg_search_time": float(sum(times) / len(times)),
                "min_search_time": float(min(times)),
                "explored_nodes": first["explored_nodes_count"],
                "path_length": first["path_length"],
                "peak_memory_bytes": int(peak),
                "time_complexity": TIME_COMPLEXITY[name],
                "space_complexity": SPACE_COMPLEXITY[name],
            }

        return {
            "success": True,
            "error": None,
            "iterations": int(iterations),
            "algorithms": names,
            "results": results,
            "time_comparison": {n: results[n]["avg_search_time"] for n in names},
            "explored_comparison": {n: results[n]["explored_nodes"] for n in names},
            "path_length_comparison": {n: results[n]["path_length"] for n in names},
            "space_complexity": {n: results[n]["space_complexity"] for n in names},
            "recommendations": build_recommendations(results),
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity (see ComplexityEvaluator.evaluate)."""
        return self.complexity.evaluate(maze_matrix, start_point, end_point)


class ComplexityEvaluator:
    """Scores maze complexity from path length and junction structure.

    complexity_score = 100 * (path_length / total_cells) * (1 + branch_density),
    where branch_density = (branch_points + dead_ends) / open_cells.
    Branch points are open cells with three or more open neighbours; dead ends
    are open cells with exactly one open neighbour. Path length is the number
    of nodes on the shortest path between the start and end points (0 when
    no such path exists). If no points are given, the first and last open
    cells in row-major order are used.
    """

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        check = MazeValidator().validate(maze_matrix)
        if not check["valid"]:
            return self._failure("; ".join(check["error_messages"]))
        open_mask = maze_matrix == PATH_VALUE
        if not open_mask.any():
            return self._failure("maze has no open path cells")
        rows, cols = maze_matrix.shape
        positions = np.argwhere(open_mask)
        start = start_point if start_point is not None else positions[0].tolist()
        end = end_point if end_point is not None else positions[-1].tolist()

        try:
            res = BFSSolver().solve(maze_matrix, start, end)
            path_length = int(res["path_length"]) if res["found_solution"] else 0
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        branch_points = 0
        dead_ends = 0
        for r, c in positions:
            r, c = int(r), int(c)
            degree = 0
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
                    degree += 1
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_cells = int(open_mask.sum())
        total_cells = rows * cols
        path_ratio = path_length / total_cells
        branch_density = (branch_points + dead_ends) / open_cells
        score = round(100.0 * path_ratio * (1.0 + branch_density), 2)

        difficulty = DEFAULT_DIFFICULTY
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "total_cells": total_cells,
                "shape": [rows, cols],
            },
        }

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "statistics": {},
        }
