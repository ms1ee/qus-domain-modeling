"""Performance comparison and maze complexity evaluation.

Output convention: 1 = path, 0 = wall.
"""

import statistics
import tracemalloc

import numpy as np

import config
from algorithms.bfs_solver import bfs_solve
from algorithms.common import (
    OPEN_VALUE,
    coerce_maze_matrix,
    farthest_open_cell,
    iter_open_neighbors,
    prepare_search,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare search algorithms on a maze and evaluate maze complexity."""

    SPACE_COMPLEXITY = {
        "dfs": ("O(V)", "explicit stack plus visited map; often small for single-path search"),
        "bfs": ("O(V)", "FIFO queue and parent map keep the whole frontier"),
        "astar": ("O(V)", "priority queue, g-score and parent maps"),
    }

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=config.DEFAULT_ITERATIONS,
    ):
        """Benchmark the given algorithms on one maze.

        Returns a dict with: success, error, results (per algorithm statistics),
        time_comparison, explored_comparison, path_length_comparison,
        space_complexity, report_text and recommendations (list of str).
        """
        report = {
            "success": False,
            "error": None,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "report_text": "",
            "recommendations": [],
        }
        try:
            maze, start, end = prepare_search(maze_matrix, start_point, end_point)
            names = self._normalize_algorithms(algorithms)
            iterations = self._check_iterations(iterations)

            for name in names:
                stats = self._benchmark(name, maze, start, end, iterations)
                report["results"][name] = stats
                report["time_comparison"][name] = stats["avg_search_time"]
                report["explored_comparison"][name] = stats["avg_explored_nodes"]
                report["path_length_comparison"][name] = stats["path_length"]
                big_o, description = self.SPACE_COMPLEXITY[name]
                report["space_complexity"][name] = {
                    "big_o": big_o,
                    "description": description,
                    "peak_memory_bytes": stats["peak_memory_bytes"],
                }

            report["recommendations"] = self._build_recommendations(report["results"])
            report["report_text"] = self._format_report(report)
            report["success"] = True
        except Exception as exc:
            report["error"] = f"performance comparison failed: {exc}"
        return report

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        The start is the first path cell in row-major order and the end is the
        farthest reachable path cell. The complexity score is the solution path
        length as a percentage of all path cells (capped at 100). Branch points
        (>= 3 open neighbours) and dead ends (exactly 1 open neighbour) are
        reported as statistics and are not part of the path-length score.

        Returns a dict with: success, error, complexity_score, difficulty_level,
        statistics (path_length, branch_points, dead_ends, open_cells, total_cells,
        start_point, end_point).
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": None,
            "difficulty_level": None,
            "statistics": {},
        }
        try:
            maze = coerce_maze_matrix(maze_matrix)
            open_mask = maze == OPEN_VALUE
            open_cells = int(np.count_nonzero(open_mask))
            if open_cells == 0:
                raise ValueError(f"maze has no path cells (value {OPEN_VALUE})")

            first = np.argwhere(open_mask)[0]
            start = (int(first[0]), int(first[1]))
            end = farthest_open_cell(maze, start)
            solution = bfs_solve(maze, start, end)
            path_length = int(solution["path_length"])

            branch_points, dead_ends = self._count_junctions(maze)
            score = round(min(100.0, 100.0 * path_length / open_cells), 2)

            result.update(
                success=True,
                complexity_score=score,
                difficulty_level=self._difficulty(score),
                statistics={
                    "path_length": path_length,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_cells": open_cells,
                    "total_cells": int(maze.size),
                    "start_point": [start[0], start[1]],
                    "end_point": [end[0], end[1]],
                },
            )
        except Exception as exc:
            result["error"] = f"complexity evaluation failed: {exc}"
        return result

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            algorithms = config.DEFAULT_COMPARISON_ALGORITHMS
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        names = []
        for algorithm in algorithms:
            canonical = PathFinder.resolve_algorithm(algorithm)
            if canonical not in names:
                names.append(canonical)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    @staticmethod
    def _check_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError(f"iterations must be an integer, got {type(iterations).__name__}")
        if iterations < config.MIN_ITERATIONS:
            raise ValueError(f"iterations must be at least {config.MIN_ITERATIONS}")
        return int(iterations)

    def _benchmark(self, name, maze, start, end, iterations):
        times, explored, lengths = [], [], []
        found_all = True
        for _ in range(iterations):
            run = self._finder.solve(name, maze, start, end)
            if run["error"]:
                raise ValueError(run["error"])
            times.append(run["search_time"])
            explored.append(run["explored_nodes_count"])
            lengths.append(run["path_length"])
            found_all = found_all and run["found_solution"]

        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self._finder.solve(name, maze, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()

        return {
            "algorithm": name,
            "found_solution": found_all,
            "iterations": iterations,
            "avg_search_time": statistics.mean(times),
            "min_search_time": min(times),
            "max_search_time": max(times),
            "std_search_time": statistics.pstdev(times),
            "avg_explored_nodes": statistics.mean(explored),
            "path_length": lengths[-1],
            "peak_memory_bytes": int(peak),
        }

    @staticmethod
    def _build_recommendations(results):
        recommendations = []
        found = [name for name, stats in results.items() if stats["found_solution"]]
        if not found:
            recommendations.append(
                "No algorithm found a path; verify that the start and end points are connected."
            )
            return recommendations

        fastest = min(found, key=lambda n: results[n]["avg_search_time"])
        recommendations.append(
            f"Fastest on this maze: {fastest} "
            f"(avg {results[fastest]['avg_search_time']:.6f} s)."
        )
        fewest = min(found, key=lambda n: results[n]["avg_explored_nodes"])
        recommendations.append(
            f"Fewest nodes explored: {fewest} "
            f"(avg {results[fewest]['avg_explored_nodes']:.1f} nodes)."
        )
        shortest_len = min(results[n]["path_length"] for n in found)
        shortest = [n for n in found if results[n]["path_length"] == shortest_len]
        recommendations.append(
            f"Shortest path length: {shortest_len} cells (found by {', '.join(shortest)})."
        )
        if "bfs" in found and "astar" in found:
            bfs_stats = results["bfs"]
            astar_stats = results["astar"]
            if bfs_stats["path_length"] == astar_stats["path_length"]:
                recommendations.append(
                    "BFS and A* returned equal-length optimal paths, as expected; "
                    "BFS is suited to finding shortest paths in multi-path mazes."
                )
            if bfs_stats["avg_explored_nodes"] > 0:
                reduction = 100.0 * (
                    bfs_stats["avg_explored_nodes"] - astar_stats["avg_explored_nodes"]
                ) / bfs_stats["avg_explored_nodes"]
                if reduction > 0:
                    recommendations.append(
                        f"A* explored {reduction:.1f}% fewer nodes than BFS; A* is recommended "
                        "for large or complex mazes where search effort matters."
                    )
                else:
                    recommendations.append(
                        f"On this maze A* explored {-reduction:.1f}% more nodes than BFS; "
                        "for small, simple mazes BFS or A* are both acceptable."
                    )
        if "dfs" in found:
            dfs_len = results["dfs"]["path_length"]
            if dfs_len > shortest_len:
                recommendations.append(
                    f"DFS path is {dfs_len - shortest_len} cells longer than the shortest path; "
                    "DFS suits single-path searches with low memory use, not shortest-path needs."
                )
            else:
                recommendations.append(
                    "DFS found a shortest path on this maze, but it does not guarantee optimality."
                )
        lowest_memory = min(found, key=lambda n: results[n]["peak_memory_bytes"])
        recommendations.append(
            f"Lowest peak memory: {lowest_memory} "
            f"({results[lowest_memory]['peak_memory_bytes']} bytes)."
        )
        return recommendations

    @staticmethod
    def _format_report(report):
        lines = ["Algorithm performance comparison", "=" * 32]
        header = f"{'algorithm':<10}{'avg_time(s)':>14}{'explored':>12}{'path_len':>10}{'peak_mem(B)':>14}"
        lines.append(header)
        for name, stats in report["results"].items():
            lines.append(
                f"{name:<10}{stats['avg_search_time']:>14.6f}"
                f"{stats['avg_explored_nodes']:>12.1f}{stats['path_length']:>10d}"
                f"{stats['peak_memory_bytes']:>14d}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {text}" for text in report["recommendations"])
        return "\n".join(lines)

    @staticmethod
    def _count_junctions(maze):
        branch_points = 0
        dead_ends = 0
        for row, col in np.argwhere(maze == OPEN_VALUE):
            degree = sum(1 for _ in iter_open_neighbors(maze, int(row), int(col)))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1
        return branch_points, dead_ends

    @staticmethod
    def _difficulty(score):
        for limit, label in config.DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return config.EXPERT_LABEL
