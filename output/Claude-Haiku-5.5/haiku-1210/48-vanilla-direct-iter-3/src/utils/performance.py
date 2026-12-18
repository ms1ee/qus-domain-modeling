"""Algorithm benchmarking, comparison reports and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from algorithms.common import bfs_distances, ensure_maze, farthest_cell, parse_point
from config import get_config
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case for the path stack and visited matrix; lowest typical memory",
    "bfs": "O(V) for the queue and parent map; can hold a whole wavefront in memory",
    "astar": "O(V) for the open heap, closed set and g-scores; heap adds some overhead",
}
DEFAULT_ALGORITHMS = ["dfs", "bfs", "astar"]


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self._finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Benchmark several algorithms on one maze.

        Args:
            maze_matrix: 2-D 0/1 maze.
            start_point, end_point: [row, col] coordinates.
            algorithms: list of names, default ["dfs", "bfs", "astar"].
            iterations: number of timed runs per algorithm (default from config).

        Returns:
            dict with success, error, iterations, algorithms (per-algorithm
            statistics), time_comparison, explored_comparison,
            path_length_comparison, space_analysis and recommendations.
        """
        report = {
            "success": False,
            "error": None,
            "iterations": 0,
            "algorithms": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "space_analysis": {},
            "recommendations": [],
        }
        try:
            maze = ensure_maze(maze_matrix)
            start = parse_point(start_point, maze.shape, "start_point")
            end = parse_point(end_point, maze.shape, "end_point")
            names = self._normalize_algorithms(algorithms)
            iters = self._normalize_iterations(iterations)
        except ValueError as exc:
            report["error"] = str(exc)
            report["recommendations"] = ["Fix the input error and rerun the comparison."]
            return report

        report["iterations"] = iters
        for name in names:
            stats = self._benchmark(name, maze, start, end, iters)
            report["algorithms"][name] = stats
            if stats["error"] is None:
                report["time_comparison"][name] = stats["time_mean"]
                report["explored_comparison"][name] = stats["explored_nodes"]
                report["path_length_comparison"][name] = stats["path_length"]
                report["space_analysis"][name] = {
                    "peak_memory_bytes": stats["peak_memory_bytes"],
                    "theoretical": SPACE_COMPLEXITY[name],
                }

        report["recommendations"] = self._build_recommendations(report["algorithms"])
        report["success"] = any(s["error"] is None for s in report["algorithms"].values())
        if not report["success"]:
            report["error"] = "no algorithm could be benchmarked"
        return report

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate structural complexity of a maze.

        Score = path_length + 2 * branch_points + dead_ends, where path_length is
        the number of cells on the shortest start-to-end path. Difficulty levels
        are taken from the configured thresholds.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics.
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "statistics": {},
        }
        try:
            maze = ensure_maze(maze_matrix)
            rows, cols = maze.shape
            open_mask = (maze == 0).astype(np.int64)
            open_cells = int(open_mask.sum())
            if open_cells == 0:
                raise ValueError("maze has no open cells")

            deg = np.zeros_like(open_mask)
            deg[1:, :] += open_mask[:-1, :]
            deg[:-1, :] += open_mask[1:, :]
            deg[:, 1:] += open_mask[:, :-1]
            deg[:, :-1] += open_mask[:, 1:]
            deg = deg * open_mask
            branch_points = int(np.count_nonzero(deg >= 3))
            dead_ends = int(np.count_nonzero(deg == 1))

            grid = (maze == 0).tolist()
            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = parse_point(start_point, maze.shape, "start_point")
            if end_point is None:
                end = farthest_cell(grid, start)
            else:
                end = parse_point(end_point, maze.shape, "end_point")

            dist = bfs_distances(grid, start)
            reachable = end in dist
            path_length = dist[end] + 1 if reachable else 0

            score = path_length + 2 * branch_points + dead_ends
            thresholds = get_config().get("complexity_thresholds", {"easy": 50, "medium": 150, "hard": 400})
            if score <= thresholds["easy"]:
                difficulty = "easy"
            elif score <= thresholds["medium"]:
                difficulty = "medium"
            elif score <= thresholds["hard"]:
                difficulty = "hard"
            else:
                difficulty = "expert"

            result.update(
                {
                    "success": True,
                    "complexity_score": round(float(score), 2),
                    "difficulty": difficulty,
                    "statistics": {
                        "shape": [rows, cols],
                        "start_point": [start[0], start[1]],
                        "end_point": [end[0], end[1]],
                        "reachable": reachable,
                        "path_length": path_length,
                        "branch_points": branch_points,
                        "dead_ends": dead_ends,
                        "open_cells": open_cells,
                        "wall_cells": rows * cols - open_cells,
                        "density": round(open_cells / (rows * cols), 4),
                    },
                }
            )
        except ValueError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001
            result["error"] = f"unexpected error during complexity evaluation: {exc}"
        return result

    # ----- helpers -------------------------------------------------------

    def _normalize_algorithms(self, algorithms):
        if algorithms is None:
            algorithms = DEFAULT_ALGORITHMS
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names = []
        for algo in algorithms:
            key = self._finder.normalize_algorithm(algo)
            if key not in names:
                names.append(key)
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if iterations is None:
            iterations = get_config().get("default_iterations", 5)
        if isinstance(iterations, bool) or not isinstance(iterations, int):
            raise ValueError(f"iterations must be an integer, got {iterations!r}")
        if iterations < 1:
            raise ValueError("iterations must be at least 1")
        return iterations

    def _benchmark(self, name, maze, start, end, iterations):
        stats = {
            "algorithm": name,
            "error": None,
            "found_solution": False,
            "iterations": 0,
            "time_mean": 0.0,
            "time_min": 0.0,
            "time_max": 0.0,
            "time_stdev": 0.0,
            "explored_nodes": 0,
            "path_length": 0,
            "peak_memory_bytes": 0,
            "space_complexity": SPACE_COMPLEXITY[name],
        }
        times = []
        for run in range(iterations):
            res = self._finder.solve(name, maze, start, end)
            if res["error"] is not None:
                stats["error"] = res["error"]
                break
            times.append(res["search_time"])
            if run == 0:
                stats["found_solution"] = res["found_solution"]
                stats["explored_nodes"] = res["explored_nodes_count"]
                stats["path_length"] = res["path_length"]
        if stats["error"] is None and times:
            stats["iterations"] = len(times)
            stats["time_mean"] = statistics.mean(times)
            stats["time_min"] = min(times)
            stats["time_max"] = max(times)
            stats["time_stdev"] = statistics.pstdev(times) if len(times) > 1 else 0.0
            stats["peak_memory_bytes"] = self._peak_memory(name, maze, start, end)
        return stats

    def _peak_memory(self, name, maze, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            base = tracemalloc.get_traced_memory()[0]
            self._finder.solve(name, maze, start, end)
            peak = tracemalloc.get_traced_memory()[1]
            return int(max(0, peak - base))
        finally:
            if not was_tracing:
                tracemalloc.stop()

    @staticmethod
    def _build_recommendations(results):
        recs = []
        for name, res in results.items():
            if res["error"] is not None:
                recs.append(f"{name.upper()} could not be benchmarked: {res['error']}")
        ok = {
            n: r for n, r in results.items()
            if r["error"] is None and r["found_solution"]
        }
        if not ok:
            recs.append(
                "No algorithm found a path between start and end; verify the start/end "
                "points and the maze connectivity."
            )
            return recs

        fastest = min(ok, key=lambda n: ok[n]["time_mean"])
        recs.append(
            f"Fastest average search: {fastest.upper()} "
            f"({ok[fastest]['time_mean'] * 1000:.3f} ms mean over {ok[fastest]['iterations']} runs)."
        )
        fewest = min(ok, key=lambda n: ok[n]["explored_nodes"])
        recs.append(
            f"Fewest nodes explored: {fewest.upper()} ({ok[fewest]['explored_nodes']} nodes)."
        )
        shortest = min(r["path_length"] for r in ok.values())
        best = [n.upper() for n in ok if ok[n]["path_length"] == shortest]
        recs.append(f"Shortest path length: {shortest} cells, found by {', '.join(best)}.")

        if "bfs" in ok and "astar" in ok:
            b = ok["bfs"]["explored_nodes"]
            a = ok["astar"]["explored_nodes"]
            if b > 0 and a / b <= 0.8:
                recs.append(
                    f"A* explored {a / b * 100:.0f}% of the nodes BFS explored while returning "
                    "a path of the same optimal length; prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    "A* explored a similar number of nodes to BFS on this maze; BFS is simple "
                    "and sufficient for small or multi-path mazes, and it also guarantees "
                    "the shortest path."
                )
        if "bfs" in ok or "astar" in ok:
            recs.append("Use BFS or A* when the shortest path must be guaranteed.")
        if "dfs" in ok:
            d_len = ok["dfs"]["path_length"]
            if d_len > shortest:
                recs.append(
                    f"DFS path is {d_len - shortest} cells longer than the optimal path; use DFS "
                    "only when any valid path is acceptable (single-path scenarios)."
                )
            else:
                recs.append(
                    "DFS found a shortest path on this maze, but this is not guaranteed on "
                    "multi-path mazes."
                )
        lowest_mem = min(ok, key=lambda n: ok[n]["peak_memory_bytes"])
        recs.append(
            f"Lowest peak memory during search: {lowest_mem.upper()} "
            f"({ok[lowest_mem]['peak_memory_bytes']} bytes)."
        )
        return recs
