"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import math
import tracemalloc

import numpy as np

from algorithms.common import check_maze_format, check_point, farthest_point
from config import DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS, DIFFICULTY_TOP_LABEL, SUPPORTED_SOLVERS
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": {
        "time": "O(V + E)",
        "space": "O(V): stack of frontier nodes plus parent map (worst case depth V)",
    },
    "bfs": {
        "time": "O(V + E)",
        "space": "O(V): queue plus parent map (grows with the search frontier)",
    },
    "astar": {
        "time": "O(E log V) with a consistent Manhattan heuristic",
        "space": "O(V): open heap, g-score map and closed set",
    },
}

ALGORITHM_TRAITS = {
    "dfs": "low bookkeeping and fast on tree-like mazes, but paths are not guaranteed to be short",
    "bfs": "guarantees the shortest path on unweighted grids and suits multi-path mazes",
    "astar": "guarantees the shortest path while exploring far fewer nodes in large or complex mazes",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Benchmark the given algorithms on one maze.

        Args:
            maze_matrix: uint8 maze matrix.
            start_point, end_point: [row, col] coordinates.
            algorithms: list of "dfs", "bfs", "astar" (default: all).
            iterations: number of timed runs per algorithm.

        Returns:
            dict with success, results (per-algorithm statistics), time_comparison,
            explored_comparison, path_length_comparison, fastest, fewest_explored,
            shortest_path, report (text), recommendations (list[str]), error.
        """
        try:
            errors = check_maze_format(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                    or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            names = self._normalize_algorithms(algorithms)
            start = check_point(maze_matrix, start_point, "start_point")
            end = check_point(maze_matrix, end_point, "end_point")
        except (TypeError, ValueError) as exc:
            return self._error_report(str(exc))

        results = {}
        for name in names:
            results[name] = self._benchmark(name, maze_matrix, start, end, int(iterations))
            if results[name].get("error"):
                return self._error_report(results[name]["error"])

        found = [n for n in names if results[n]["found_solution"]]
        report = {
            "success": True,
            "results": results,
            "time_comparison": {n: results[n]["avg_time"] for n in names},
            "explored_comparison": {n: results[n]["explored_nodes"] for n in names},
            "path_length_comparison": {n: results[n]["path_length"] for n in names},
            "fastest": min(found, key=lambda n: results[n]["avg_time"]) if found else None,
            "fewest_explored": (
                min(found, key=lambda n: results[n]["explored_nodes"]) if found else None
            ),
            "shortest_path": (
                min(found, key=lambda n: results[n]["path_length"]) if found else None
            ),
            "space_complexity": {n: SPACE_COMPLEXITY[n] for n in names},
            "recommendations": self._build_recommendations(results),
            "error": None,
        }
        report["report"] = self._format_report(results, names, iterations)
        return report

    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        The score combines the longest shortest-path length (double-sweep BFS)
        scaled by branch density, plus the square root of the open cell count,
        so larger mazes score higher.

        Returns:
            dict with success, complexity_score, difficulty_level, path_length,
            branch_points, dead_ends, statistics, error.
        """
        errors = check_maze_format(maze_matrix)
        if errors:
            return self._complexity_error("; ".join(errors))

        open_mask = maze_matrix == 0
        open_cells = int(np.count_nonzero(open_mask))
        if open_cells == 0:
            return self._complexity_error("maze contains no open (0) cells")

        first = tuple(int(v) for v in np.argwhere(open_mask)[0])
        point_a, _ = farthest_point(maze_matrix, first)
        point_b, path_length = farthest_point(maze_matrix, point_a)

        padded = np.pad(open_mask.astype(np.int32), 1)
        neighbor_counts = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(open_mask & (neighbor_counts >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (neighbor_counts == 1)))

        branch_ratio = branch_points / open_cells
        score = round(path_length * (1.0 + branch_ratio) + math.sqrt(open_cells), 2)
        difficulty = DIFFICULTY_TOP_LABEL
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                difficulty = label
                break

        return {
            "success": True,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "wall_cells": int(maze_matrix.size - open_cells),
                "dimensions": list(maze_matrix.shape),
                "endpoints": [list(point_a), list(point_b)],
            },
            "error": None,
        }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            return list(SUPPORTED_SOLVERS)
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of names")
        names = []
        for algorithm in algorithms:
            name = algorithm.lower() if isinstance(algorithm, str) else repr(algorithm)
            if name not in SUPPORTED_SOLVERS:
                raise ValueError(
                    f"unsupported algorithm {algorithm!r}; choose from {', '.join(SUPPORTED_SOLVERS)}"
                )
            if name not in names:
                names.append(name)
        return names

    def _benchmark(self, name, maze_matrix, start, end, iterations):
        times = []
        last = None
        for _ in range(iterations):
            last = self.path_finder.solve(name, maze_matrix, list(start), list(end))
            if last.get("error"):
                return {"error": last["error"]}
            times.append(last["search_time"])

        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self.path_finder.solve(name, maze_matrix, list(start), list(end))
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()

        return {
            "found_solution": last["found_solution"],
            "avg_time": sum(times) / len(times),
            "min_time": min(times),
            "max_time": max(times),
            "explored_nodes": last["explored_nodes_count"],
            "path_length": last["path_length"],
            "peak_memory_bytes": int(peak),
            "space_complexity": SPACE_COMPLEXITY[name],
            "error": None,
        }

    @staticmethod
    def _build_recommendations(results):
        names = list(results)
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            return [
                "No algorithm found a path; check that start and end are open cells "
                "in the same connected region."
            ]

        recommendations = []
        missing = [n for n in names if n not in found]
        if missing:
            recommendations.append(
                f"{', '.join(m.upper() for m in missing)} did not find a path while others did; "
                "verify the maze connectivity."
            )

        lengths = {n: results[n]["path_length"] for n in found}
        best_length = min(lengths.values())
        optimal = [n for n in found if lengths[n] == best_length]

        fastest = min(found, key=lambda n: results[n]["avg_time"])
        recommendations.append(
            f"{fastest.upper()} had the lowest average search time "
            f"({results[fastest]['avg_time'] * 1000:.3f} ms) in this run."
        )

        if "dfs" in found and lengths["dfs"] > best_length:
            recommendations.append(
                f"DFS path length {lengths['dfs']} is longer than the shortest length "
                f"{best_length}; use BFS or A* when the shortest route matters."
            )

        if "bfs" in optimal:
            recommendations.append(
                f"BFS guarantees the shortest path (length {best_length}); "
                "it is recommended for multi-path mazes."
            )

        if "bfs" in found and "astar" in found:
            bfs_explored = results["bfs"]["explored_nodes"]
            astar_explored = results["astar"]["explored_nodes"]
            if lengths["bfs"] == lengths["astar"]:
                recommendations.append(
                    f"BFS and A* returned paths of identical length ({lengths['bfs']}), "
                    "confirming A* optimality."
                )
            ratio = astar_explored / bfs_explored if bfs_explored else 1.0
            if ratio <= 0.8:
                recommendations.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored "
                    f"({astar_explored} vs {bfs_explored}); A* is recommended for large or complex mazes."
                )
            else:
                recommendations.append(
                    f"A* explored {ratio:.0%} of BFS's nodes ({astar_explored} vs {bfs_explored}) "
                    "on this maze; BFS is adequate for small or simple mazes."
                )

        lowest_memory = min(found, key=lambda n: results[n]["peak_memory_bytes"])
        recommendations.append(
            f"{lowest_memory.upper()} used the least peak memory "
            f"({results[lowest_memory]['peak_memory_bytes'] / 1024:.1f} KB); "
            "prefer it when memory is constrained."
        )
        return recommendations

    @staticmethod
    def _format_report(results, names, iterations):
        lines = [
            f"Algorithm comparison ({iterations} iteration(s) per algorithm)",
            f"{'Algorithm':<10}{'AvgTime(ms)':>13}{'Explored':>10}{'PathLen':>9}"
            f"{'Found':>7}{'PeakMem(KB)':>13}",
        ]
        for name in names:
            stats = results[name]
            lines.append(
                f"{name.upper():<10}{stats['avg_time'] * 1000:>13.3f}"
                f"{stats['explored_nodes']:>10}{stats['path_length']:>9}"
                f"{str(stats['found_solution']):>7}{stats['peak_memory_bytes'] / 1024:>13.1f}"
            )
        for name in names:
            lines.append(f"{name.upper()}: {ALGORITHM_TRAITS[name]}")
        return "\n".join(lines)

    @staticmethod
    def _error_report(message):
        return {
            "success": False,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "fastest": None,
            "fewest_explored": None,
            "shortest_path": None,
            "space_complexity": {},
            "recommendations": [],
            "report": "",
            "error": message,
        }

    @staticmethod
    def _complexity_error(message):
        return {
            "success": False,
            "complexity_score": None,
            "difficulty_level": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "statistics": {},
            "error": message,
        }
