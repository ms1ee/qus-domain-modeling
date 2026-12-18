"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from algorithms._common import normalize_name, neighbours, open_grid, farthest_cell
from config import SUPPORTED_SOLVERS, DEFAULT_ITERATIONS, COMPLEXITY_THRESHOLDS
from maze_validator import MazeValidator
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case for stack and parent map; usually O(depth) on tree-like mazes",
    "bfs": "O(V) for queue and parent map; the queue holds the BFS frontier",
    "astar": "O(V) for open heap, g-score and parent maps",
}


class PerformanceAnalyzer:
    """Benchmark pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms, iterations=DEFAULT_ITERATIONS):
        """Compare algorithms on one maze.

        Returns dict with keys: success, error, results (per-algorithm time,
        explored nodes, path length, peak memory, space complexity),
        explored_comparison, path_length_comparison, time_comparison,
        recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "results": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "time_comparison": {},
            "recommendations": [],
        }
        try:
            names = self._normalize_algorithms(algorithms)
            iterations = self._check_iterations(iterations)
            validation = MazeValidator().validate(maze_matrix, start_point, end_point)
            if not validation["valid"]:
                raise ValueError(f"invalid input: {validation['error_message']}")

            for name in names:
                report["results"][name] = self._benchmark(
                    name, maze_matrix, start_point, end_point, iterations
                )
            for name, res in report["results"].items():
                report["explored_comparison"][name] = res["explored_nodes_count"]
                report["path_length_comparison"][name] = res["path_length"]
                report["time_comparison"][name] = res["avg_time"]
            report["recommendations"] = self._build_recommendations(report["results"])
            report["success"] = True
        except Exception as exc:  # noqa: BLE001
            report["error"] = f"comparison failed: {exc}"
        return report

    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        The complexity score is 100 * (shortest path length between the first
        open cell and the farthest reachable cell) / (total number of cells).
        Branch points and dead ends are reported as statistics but are not
        part of the score. Returns dict with keys: success, error,
        complexity_score, difficulty_level, path_length, branch_points,
        dead_ends, start_point, end_point, statistics.
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "start_point": None,
            "end_point": None,
            "statistics": {},
        }
        try:
            validation = MazeValidator().validate(maze_matrix)
            if not validation["valid"]:
                raise ValueError(f"invalid maze matrix: {validation['error_message']}")
            maze = np.asarray(maze_matrix)
            rows, cols = maze.shape
            grid = open_grid(maze)
            open_cells = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c]]
            if not open_cells:
                raise ValueError("maze contains no path cells")

            start = open_cells[0]
            end, dist = farthest_cell(grid, start)
            path_length = dist[end]

            branch_points = 0
            dead_ends = 0
            for r, c in open_cells:
                degree = sum(1 for n_r, n_c in neighbours(r, c, rows, cols) if grid[n_r][n_c])
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            total_cells = rows * cols
            score = min(100.0, 100.0 * path_length / total_cells)
            if score >= COMPLEXITY_THRESHOLDS["hard"]:
                difficulty = "hard"
            elif score >= COMPLEXITY_THRESHOLDS["medium"]:
                difficulty = "medium"
            else:
                difficulty = "easy"

            report.update(
                success=True,
                complexity_score=round(score, 2),
                difficulty_level=difficulty,
                path_length=path_length,
                branch_points=branch_points,
                dead_ends=dead_ends,
                start_point=[start[0], start[1]],
                end_point=[end[0], end[1]],
            )
            report["statistics"] = {
                "maze_shape": [rows, cols],
                "total_cells": total_cells,
                "open_cells": len(open_cells),
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
            }
        except Exception as exc:  # noqa: BLE001
            report["error"] = f"complexity evaluation failed: {exc}"
        return report

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise ValueError("algorithms must be a list of algorithm names")
        names = []
        for algorithm in algorithms:
            name = normalize_name(algorithm)
            if name not in SUPPORTED_SOLVERS:
                raise ValueError(f"unsupported algorithm '{algorithm}'")
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    @staticmethod
    def _check_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise ValueError("iterations must be an integer")
        if iterations < 1:
            raise ValueError("iterations must be at least 1")
        return int(iterations)

    def _benchmark(self, name, maze_matrix, start_point, end_point, iterations):
        times = []
        last = None
        for _ in range(iterations):
            res = self._finder.solve(name, maze_matrix, start_point, end_point)
            if not res["success"]:
                raise ValueError(res["error"])
            times.append(res["search_time"])
            last = res
        peak = self._peak_memory(name, maze_matrix, start_point, end_point)
        return {
            "found_solution": last["found_solution"],
            "path_length": last["path_length"],
            "explored_nodes_count": last["explored_nodes_count"],
            "avg_time": statistics.mean(times),
            "min_time": min(times),
            "max_time": max(times),
            "std_time": statistics.pstdev(times),
            "peak_memory_bytes": peak,
            "space_complexity": SPACE_COMPLEXITY[name],
        }

    def _peak_memory(self, name, maze_matrix, start_point, end_point):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            baseline, _ = tracemalloc.get_traced_memory()
            self._finder.solve(name, maze_matrix, start_point, end_point)
            _, peak = tracemalloc.get_traced_memory()
            return int(max(0, peak - baseline))
        finally:
            if not was_tracing:
                tracemalloc.stop()

    @staticmethod
    def _build_recommendations(results):
        recs = []
        found = {name: res for name, res in results.items() if res["found_solution"]}
        if not found:
            return [
                "No algorithm found a path between the start and end points; "
                "verify that both points lie in the same connected region."
            ]

        fastest = min(found, key=lambda n: found[n]["avg_time"])
        recs.append(
            f"Fastest on this maze: {fastest.upper()} "
            f"(average {found[fastest]['avg_time'] * 1000:.3f} ms)."
        )

        shortest_len = min(res["path_length"] for res in found.values())
        shortest_algs = [n for n, res in found.items() if res["path_length"] == shortest_len]
        recs.append(
            f"Shortest path length is {shortest_len}, reached by "
            f"{', '.join(a.upper() for a in shortest_algs)}."
        )

        if "dfs" in found:
            dfs_len = found["dfs"]["path_length"]
            if dfs_len > shortest_len:
                recs.append(
                    f"DFS returned a path {dfs_len - shortest_len} steps longer than the "
                    "shortest one; use BFS or A* when optimality matters."
                )
            else:
                recs.append(
                    "DFS found a shortest path on this maze, but this is not guaranteed in "
                    "general; use BFS or A* for guaranteed optimal paths."
                )

        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["explored_nodes_count"]
            astar_explored = found["astar"]["explored_nodes_count"]
            ratio = astar_explored / bfs_explored if bfs_explored else 1.0
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS while "
                    "returning a path of the same length; prefer A* for larger or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS on this maze; "
                    "the saving is small, so BFS is adequate for small or simple mazes."
                )

        if "dfs" in found:
            mem = {n: res["peak_memory_bytes"] for n, res in found.items()}
            if mem["dfs"] == min(mem.values()):
                recs.append(
                    "DFS used the least peak memory; it suits memory-constrained "
                    "single-path mazes."
                )

        recs.append(
            "General guidance: BFS suits finding shortest paths in multi-path mazes, "
            "A* suits complex mazes where speed matters, and DFS suits single-path "
            "mazes with limited memory."
        )
        return recs
