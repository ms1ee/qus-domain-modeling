"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import statistics
import tracemalloc
from collections import deque

from algorithms.common import check_maze_matrix, is_integer, passable_neighbors, to_grid
from config import ALGORITHM_ALIASES, DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS, PATH
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case: explicit stack plus visited set; generally low memory.",
    "bfs": "O(V) worst case: queue holds the whole frontier; memory grows with open area.",
    "astar": "O(V) worst case: open heap plus g-score map; memory grows with the frontier.",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._pathfinder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms, iterations=DEFAULT_ITERATIONS):
        """Benchmark the given algorithms on one maze.

        Args:
            maze_matrix: 2-D integer numpy array (0 path, 1 wall).
            start_point, end_point: [row, col] coordinates.
            algorithms: non-empty list of names such as "dfs", "bfs", "A*".
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with keys success, error, results (per algorithm), comparison
            (fastest, fewest_explored, shortest_path), recommendations (list of str)
            and report (formatted text).
        """
        try:
            maze = check_maze_matrix(maze_matrix)
            names = self._normalize_algorithms(algorithms)
            if not is_integer(iterations) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                last = self._pathfinder.solve(name, maze, start_point, end_point)
                if last.get("error"):
                    return self._failure(f"{name}: {last['error']}")
                times.append(last["search_time"])
            peak = self._measure_peak_memory(
                lambda n=name: self._pathfinder.solve(n, maze, start_point, end_point)
            )
            results[name] = {
                "found_solution": last["found_solution"],
                "average_time": statistics.mean(times),
                "min_time": min(times),
                "max_time": max(times),
                "std_time": statistics.pstdev(times) if len(times) > 1 else 0.0,
                "explored_nodes": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "peak_memory_bytes": peak,
                "space_complexity": SPACE_COMPLEXITY[name],
            }

        comparison, recommendations = self._analyze(results)
        report = self._format_report(results, comparison, recommendations)
        return {
            "success": True,
            "error": None,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        The score is the length of the longest shortest path from the first open
        cell (path length in cells) expressed as a percentage of all open cells.
        Branch points and dead ends are reported in the statistics but are not
        part of the score.

        Returns:
            dict with keys success, error, complexity_score, difficulty, statistics
            (path_length, branch_points, dead_ends, open_cells, maze_shape) and
            start_point / end_point used for the path measurement.
        """
        try:
            maze = check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._complexity_failure(str(exc))

        grid = to_grid(maze)
        rows, cols = maze.shape
        open_cells = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == PATH]
        if not open_cells:
            return self._complexity_failure("maze has no path cells")

        start = open_cells[0]
        distances = self._bfs_distances(grid, start)
        end = max(distances, key=distances.get)
        path_length = distances[end] + 1

        branch_points = 0
        dead_ends = 0
        for cell in open_cells:
            degree = len(passable_neighbors(grid, cell))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_count = len(open_cells)
        score = round(100.0 * path_length / open_count, 2)
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": self._difficulty(score),
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "maze_shape": [rows, cols],
            },
            "start_point": list(start),
            "end_point": list(end),
        }

    # ----- helpers -----

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names = []
        for item in algorithms:
            key = ALGORITHM_ALIASES.get(str(item).strip().lower())
            if key is None:
                raise ValueError(f"unsupported algorithm {item!r}; choose from dfs, bfs, astar")
            if key not in names:
                names.append(key)
        return names

    @staticmethod
    def _measure_peak_memory(func):
        started = not tracemalloc.is_tracing()
        if started:
            tracemalloc.start()
        tracemalloc.reset_peak()
        baseline = tracemalloc.get_traced_memory()[0]
        func()
        peak = tracemalloc.get_traced_memory()[1]
        if started:
            tracemalloc.stop()
        return max(0, peak - baseline)

    @staticmethod
    def _analyze(results):
        found = [name for name in results if results[name]["found_solution"]]
        comparison = {"fastest": None, "fewest_explored": None, "shortest_path": None}
        recommendations = []

        if not found:
            recommendations.append(
                "No algorithm found a path; verify that the start and end points are connected."
            )
            return comparison, recommendations

        fastest = min(found, key=lambda n: results[n]["average_time"])
        fewest = min(found, key=lambda n: results[n]["explored_nodes"])
        shortest = min(found, key=lambda n: results[n]["path_length"])
        comparison = {"fastest": fastest, "fewest_explored": fewest, "shortest_path": shortest}

        optimal = results[shortest]["path_length"]
        for name in found:
            length = results[name]["path_length"]
            if length > optimal:
                recommendations.append(
                    f"{name.upper()} returned a path of {length} cells, {length - optimal} longer "
                    f"than the optimal {optimal}; use BFS or A* when the shortest path is required."
                )

        if "bfs" in found and "astar" in found:
            bfs_res = results["bfs"]
            astar_res = results["astar"]
            if bfs_res["path_length"] == astar_res["path_length"]:
                recommendations.append(
                    "BFS and A* both found an optimal path of the same length; BFS is the simplest "
                    "choice when multiple routes exist, while A* is more efficient on larger mazes."
                )
            if bfs_res["explored_nodes"] > 0 and astar_res["explored_nodes"] < bfs_res["explored_nodes"]:
                saving = (1 - astar_res["explored_nodes"] / bfs_res["explored_nodes"]) * 100
                recommendations.append(
                    f"A* explored {astar_res['explored_nodes']} nodes versus {bfs_res['explored_nodes']} "
                    f"for BFS ({saving:.1f}% fewer); prefer A* for large or complex mazes."
                )
            else:
                recommendations.append(
                    "A* did not reduce the explored node count in this maze; BFS is sufficient "
                    "for small or simple mazes."
                )

        if "dfs" in found:
            dfs_res = results["dfs"]
            recommendations.append(
                f"DFS explored {dfs_res['explored_nodes']} nodes using about "
                f"{dfs_res['peak_memory_bytes']} bytes of peak memory; it suits finding any single "
                "path with low memory but does not guarantee the shortest route."
            )

        recommendations.append(
            f"Fastest in this run: {fastest.upper()} ({results[fastest]['average_time']:.6f} s average)."
        )
        return comparison, recommendations

    @staticmethod
    def _format_report(results, comparison, recommendations):
        lines = [
            f"{'Algorithm':<10}{'Avg time (s)':>15}{'Explored':>12}{'Path length':>14}{'Peak mem (B)':>15}",
        ]
        for name, res in results.items():
            lines.append(
                f"{name:<10}{res['average_time']:>15.6f}{res['explored_nodes']:>12}"
                f"{res['path_length']:>14}{res['peak_memory_bytes']:>15}"
            )
        lines.append("")
        lines.append(f"Fastest: {comparison['fastest']}, fewest explored: {comparison['fewest_explored']}, "
                     f"shortest path: {comparison['shortest_path']}")
        lines.append("Recommendations:")
        lines.extend(f"  - {text}" for text in recommendations)
        return "\n".join(lines)

    @staticmethod
    def _bfs_distances(grid, start):
        distances = {start: 0}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for nb in passable_neighbors(grid, node):
                if nb not in distances:
                    distances[nb] = distances[node] + 1
                    queue.append(nb)
        return distances

    @staticmethod
    def _difficulty(score):
        if score >= DIFFICULTY_THRESHOLDS["hard"]:
            return "Hard"
        if score >= DIFFICULTY_THRESHOLDS["medium"]:
            return "Medium"
        return "Easy"

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "comparison": {},
            "recommendations": [],
            "report": message,
        }

    @staticmethod
    def _complexity_failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": None,
            "difficulty": None,
            "statistics": {},
            "start_point": None,
            "end_point": None,
        }
