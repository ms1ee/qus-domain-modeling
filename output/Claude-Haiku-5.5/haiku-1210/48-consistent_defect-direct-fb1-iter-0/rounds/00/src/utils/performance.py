"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc
from statistics import mean

import numpy as np

from algorithms._common import (
    ensure_matrix,
    iter_neighbors,
    normalize_algorithm,
    resolve_endpoints,
)
from config import (
    ALGORITHM_LABELS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    EXPERT_LABEL,
    PATH_VALUE,
    SOLVER_ALGORITHMS,
)
from path_finder import PathFinder

TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V)",
}

SPACE_COMPLEXITY = {
    "dfs": "O(V): explicit stack plus visited matrix; generally the lowest memory use",
    "bfs": "O(V): queue, parent map and visited set",
    "astar": "O(V): open heap, g-score map, parent map and closed set",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self, path_finder=None):
        self._finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point=None, end_point=None,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm ``iterations`` times and build a comparison report.

        Returns a dict containing success, results (per algorithm statistics),
        time_comparison, explored_comparison, path_length_comparison,
        space_complexity, recommendations and error.
        """
        try:
            matrix = ensure_matrix(maze_matrix)
            start, end = resolve_endpoints(matrix, start_point, end_point)
        except ValueError as exc:
            return self._error_report(str(exc))

        if algorithms is None:
            algorithms = list(SOLVER_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return self._error_report(f"iterations must be a positive integer, got {iterations!r}")

        keys = []
        for name in algorithms:
            key = normalize_algorithm(name, SOLVER_ALGORITHMS)
            if key is None:
                return self._error_report(f"unsupported algorithm {name!r}")
            if key not in keys:
                keys.append(key)
        if not keys:
            return self._error_report("no algorithms specified for comparison")

        results = {}
        for key in keys:
            samples = []
            for _ in range(int(iterations)):
                sample = self._finder.solve(key, matrix, start, end)
                if sample.get("error"):
                    return self._error_report(sample["error"])
                samples.append(sample)
            peak = self._measure_peak_memory(key, matrix, start, end)
            results[key] = self._summarize(key, samples, peak)

        return {
            "success": True,
            "error": None,
            "start_point": start,
            "end_point": end,
            "iterations": int(iterations),
            "results": results,
            "time_comparison": {k: results[k]["average_time_seconds"] for k in keys},
            "explored_comparison": {k: results[k]["average_explored_nodes"] for k in keys},
            "path_length_comparison": {k: results[k]["average_path_length"] for k in keys},
            "space_complexity": {k: SPACE_COMPLEXITY[k] for k in keys},
            "recommendations": self._build_recommendations(results),
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Score maze complexity from the shortest path relative to open cells.

        Branch points (3+ open neighbours) and dead ends (1 open neighbour)
        are reported as statistics; the score is based on path length.
        """
        try:
            matrix = ensure_matrix(maze_matrix)
            start, end = resolve_endpoints(matrix, start_point, end_point)
        except ValueError as exc:
            return self._error_report(str(exc))

        search = self._finder.solve("bfs", matrix, start, end)
        if search.get("error"):
            return self._error_report(search["error"])
        if not search["found_solution"]:
            return self._error_report("no path exists between start and end points")

        rows, cols = matrix.shape
        open_cells = 0
        branch_points = 0
        dead_ends = 0
        for r, c in np.argwhere(matrix == PATH_VALUE):
            open_cells += 1
            node = (int(r), int(c))
            degree = sum(
                1 for nb in iter_neighbors(node, (rows, cols)) if matrix[nb] == PATH_VALUE
            )
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        path_length = search["path_length"]
        score = round(100.0 * path_length / open_cells, 2) if open_cells else 0.0

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": self._difficulty(score),
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "total_cells": int(rows * cols),
                "start_point": start,
                "end_point": end,
            },
        }

    # ------------------------------------------------------------------ helpers

    def _measure_peak_memory(self, key, matrix, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            self._finder.solve(key, matrix, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _summarize(key, samples, peak):
        times = [s["search_time"] for s in samples]
        explored = [s["explored_nodes_count"] for s in samples]
        lengths = [s["path_length"] for s in samples]
        return {
            "label": ALGORITHM_LABELS[key],
            "found_solution": all(s["found_solution"] for s in samples),
            "average_time_seconds": mean(times),
            "min_time_seconds": min(times),
            "max_time_seconds": max(times),
            "average_explored_nodes": mean(explored),
            "average_path_length": mean(lengths),
            "peak_memory_bytes": peak,
            "time_complexity": TIME_COMPLEXITY[key],
            "space_complexity": SPACE_COMPLEXITY[key],
        }

    @staticmethod
    def _build_recommendations(results):
        recs = []
        found = [k for k, r in results.items() if r["found_solution"]]
        if not found:
            return [
                "No algorithm found a path between start and end; the maze is likely "
                "disconnected. Verify it with MazeValidator before comparing."
            ]
        label = lambda k: ALGORITHM_LABELS[k]  # noqa: E731

        shortest = min(results[k]["average_path_length"] for k in found)
        optimal = [k for k in found if results[k]["average_path_length"] <= shortest + 1e-9]
        names = ", ".join(label(k) for k in optimal)
        recs.append(
            f"Shortest path (length {shortest:.0f}) was found by {names}. BFS and A* "
            "guarantee shortest paths, so choose them when path optimality matters."
        )
        for k in found:
            if k not in optimal:
                recs.append(
                    f"{label(k)} returned a path of length "
                    f"{results[k]['average_path_length']:.0f}, longer than the shortest "
                    f"({shortest:.0f}); DFS does not guarantee shortest paths, use it when "
                    "any solution is sufficient."
                )

        fastest = min(found, key=lambda k: results[k]["average_time_seconds"])
        recs.append(
            f"{label(fastest)} was fastest in this maze "
            f"({results[fastest]['average_time_seconds']:.6f}s on average)."
        )

        fewest = min(found, key=lambda k: results[k]["average_explored_nodes"])
        recs.append(
            f"{label(fewest)} explored the fewest nodes "
            f"({results[fewest]['average_explored_nodes']:.1f} on average); it is the most "
            "search-efficient choice for this maze."
        )

        if "bfs" in found and "astar" in found:
            bfs_nodes = results["bfs"]["average_explored_nodes"]
            astar_nodes = results["astar"]["average_explored_nodes"]
            ratio = astar_nodes / bfs_nodes if bfs_nodes > 0 else 1.0
            if ratio <= 0.5:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; prefer A* "
                    "for large or complex mazes."
                )
            elif ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; A* gives a "
                    "moderate speedup and is worthwhile on larger mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored here; on small "
                    "or simple mazes BFS is sufficient and simpler."
                )

        if "dfs" in found:
            dfs_mem = results["dfs"]["peak_memory_bytes"]
            others = [results[k]["peak_memory_bytes"] for k in found if k != "dfs"]
            if others and dfs_mem <= min(others):
                recs.append(
                    "DFS used the least peak memory; it suits memory-constrained use "
                    "when a single valid path is enough."
                )
        return recs

    @staticmethod
    def _difficulty(score):
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return EXPERT_LABEL

    @staticmethod
    def _error_report(message):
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
