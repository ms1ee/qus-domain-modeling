"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from config import (
    DEFAULT_ITERATIONS,
    DIFFICULTY_EASY_LIMIT,
    DIFFICULTY_MEDIUM_LIMIT,
    PATH,
    SOLVER_ALGORITHMS,
    normalize_algorithm,
)
from path_finder import PathFinder
from utils.grid_utils import (
    as_int,
    bfs_distances,
    check_in_bounds,
    open_mask,
    parse_point,
    to_maze_array,
)

SPACE_COMPLEXITY = {
    "dfs": "Time O(V+E); space O(V) for the explicit stack, visited flags and parent map",
    "bfs": "Time O(V+E); space O(V) for the queue, visited flags and parent map",
    "astar": "Time O(E log V) with a binary heap; space O(V) for open/closed sets and g-scores",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._pathfinder = PathFinder()

    # ------------------------------------------------------------------ #
    # Algorithm comparison
    # ------------------------------------------------------------------ #
    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms,
        iterations=DEFAULT_ITERATIONS,
    ):
        """Benchmark the given algorithms on one maze.

        Returns:
            dict with success, error, results (per-algorithm statistics),
            comparison (cross-algorithm comparison), recommendations
            (list[str]) and report (formatted text).
        """
        try:
            maze = to_maze_array(maze_matrix)
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
            check_in_bounds(start, maze.shape, "start_point")
            check_in_bounds(end, maze.shape, "end_point")
            iters = as_int(iterations, "iterations")
            if iters < 1:
                raise ValueError("iterations must be at least 1")
            names = self._normalize_algorithms(algorithms)
        except ValueError as exc:
            return self._error(str(exc))

        results = {}
        for name in names:
            runs = []
            for _ in range(iters):
                res = self._pathfinder.solve(name, maze, start, end)
                if not res["success"]:
                    return self._error(res["error"])
                runs.append(res)
            results[name] = self._summarize(name, runs, maze, start, end)

        open_cells = int(np.count_nonzero(maze == PATH))
        comparison = self._build_comparison(results)
        recommendations = self._build_recommendations(results, open_cells)
        report = self._format_report(results, comparison, maze, start, end, iters)
        return {
            "success": True,
            "error": None,
            "results": results,
            "comparison": comparison,
            "recommendations": recommendations,
            "report": report,
        }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names = []
        for alg in algorithms:
            key = normalize_algorithm(alg, SOLVER_ALGORITHMS)
            if key not in names:
                names.append(key)
        return names

    def _summarize(self, name, runs, maze, start, end):
        times = [run["search_time"] for run in runs]
        explored = [run["explored_nodes_count"] for run in runs]
        last = runs[-1]
        return {
            "found_solution": all(run["found_solution"] for run in runs),
            "path_length": last["path_length"],
            "average_search_time": sum(times) / len(times),
            "min_search_time": min(times),
            "max_search_time": max(times),
            "average_explored_nodes": sum(explored) / len(explored),
            "peak_memory_bytes": self._measure_peak_memory(name, maze, start, end),
            "space_complexity": SPACE_COMPLEXITY[name],
            "iterations": len(runs),
        }

    def _measure_peak_memory(self, name, maze, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self._pathfinder.solve(name, maze, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _build_comparison(results):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        comparison = {
            "search_time": {n: r["average_search_time"] for n, r in results.items()},
            "explored_nodes": {n: r["average_explored_nodes"] for n, r in results.items()},
            "path_length": {n: r["path_length"] for n, r in results.items()},
        }
        if found:
            comparison["fastest"] = min(found, key=lambda n: found[n]["average_search_time"])
            comparison["fewest_explored"] = min(found, key=lambda n: found[n]["average_explored_nodes"])
            shortest = min(found[n]["path_length"] for n in found)
            comparison["optimal_path_length"] = shortest
            comparison["shortest_path_algorithms"] = [
                n for n in found if found[n]["path_length"] == shortest
            ]
        else:
            comparison["fastest"] = None
            comparison["fewest_explored"] = None
            comparison["optimal_path_length"] = 0
            comparison["shortest_path_algorithms"] = []
        return comparison

    @staticmethod
    def _build_recommendations(results, open_cells):
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return [
                "No algorithm found a path from start_point to end_point; check that "
                "the maze is connected and that both endpoints are open cells."
            ]

        recs = []
        missing = [n for n in results if n not in found]
        if missing:
            recs.append(
                f"{', '.join(m.upper() for m in missing)} failed to find a path while "
                "others succeeded; check the maze for consistency."
            )

        fastest = min(found, key=lambda n: found[n]["average_search_time"])
        recs.append(
            f"{fastest.upper()} had the lowest average search time "
            f"({found[fastest]['average_search_time']:.6f} s) on this maze."
        )
        least = min(found, key=lambda n: found[n]["average_explored_nodes"])
        recs.append(
            f"{least.upper()} explored the fewest nodes "
            f"({found[least]['average_explored_nodes']:.0f}) on this maze."
        )

        if "bfs" in found:
            shortest = found["bfs"]["path_length"]
            recs.append(
                "BFS guarantees the shortest path; choose it for multi-path mazes "
                "where the shortest route matters."
            )
            if "dfs" in found and found["dfs"]["path_length"] > shortest:
                recs.append(
                    f"DFS path length ({found['dfs']['path_length']}) is longer than the "
                    f"shortest path ({shortest}); use DFS only when any valid path is acceptable."
                )

        if "dfs" in found:
            recs.append(
                "DFS keeps memory usage low and suits single-path (tree-like) mazes "
                "where any route is enough."
            )

        if "astar" in found and "bfs" in found:
            a_len = found["astar"]["path_length"]
            b_len = found["bfs"]["path_length"]
            b_exp = found["bfs"]["average_explored_nodes"]
            a_exp = found["astar"]["average_explored_nodes"]
            if a_len == b_len:
                if b_exp > 0:
                    ratio = a_exp / b_exp
                    recs.append(
                        f"A* returned an optimal path of the same length as BFS while "
                        f"exploring {ratio:.0%} of the nodes BFS explored; prefer A* for "
                        "single optimal-path queries on large, complex mazes."
                    )
            else:
                recs.append(
                    "A* path length differs from BFS; verify the heuristic and implementation."
                )

        if "astar" in found and open_cells < 200:
            recs.append(
                "On small, simple mazes the overhead of A* gives little benefit; "
                "BFS or DFS may be just as fast."
            )
        return recs

    @staticmethod
    def _format_report(results, comparison, maze, start, end, iterations):
        lines = [
            "Algorithm performance comparison",
            f"Maze shape: {maze.shape[0]} x {maze.shape[1]}",
            f"Start: {list(start)}  End: {list(end)}  Iterations: {iterations}",
            "",
            f"{'Algorithm':<10}{'Found':<8}{'AvgTime(s)':<14}{'Explored':<12}"
            f"{'PathLen':<10}{'PeakMem(B)':<12}",
        ]
        for name, res in results.items():
            lines.append(
                f"{name:<10}{str(res['found_solution']):<8}"
                f"{res['average_search_time']:<14.6f}"
                f"{res['average_explored_nodes']:<12.1f}"
                f"{res['path_length']:<10}"
                f"{res['peak_memory_bytes']:<12}"
            )
        lines.append("")
        lines.append("Space complexity:")
        for name, res in results.items():
            lines.append(f"  {name}: {res['space_complexity']}")
        lines.append("")
        lines.append(f"Fastest: {comparison.get('fastest')}")
        lines.append(f"Fewest explored nodes: {comparison.get('fewest_explored')}")
        lines.append(f"Optimal path length: {comparison.get('optimal_path_length')}")
        return "\n".join(lines)

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "results": {},
            "comparison": {},
            "recommendations": [],
            "report": "",
        }

    # ------------------------------------------------------------------ #
    # Complexity evaluation
    # ------------------------------------------------------------------ #
    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        The score combines two normalised ratios (each weighted 50%):
          * junction ratio = (branch points + dead ends) / open cells
          * path ratio     = solution path length / open cells
        Scores are scaled to 0-100, so the score reflects both structure and size.

        Returns:
            dict with success, error, complexity_score, difficulty_level,
            path_length, branch_points, dead_ends and statistics (nested copy).
        """
        try:
            maze = to_maze_array(maze_matrix)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}

        open_arr = maze == PATH
        open_cells = int(np.count_nonzero(open_arr))
        if open_cells == 0:
            return {"success": False, "error": "maze has no open path cells"}

        padded = np.pad(open_arr.astype(np.int32), 1)
        neighbor_counts = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(open_arr & (neighbor_counts >= 3)))
        dead_ends = int(np.count_nonzero(open_arr & (neighbor_counts == 1)))

        first = np.argwhere(open_arr)[0]
        start = (int(first[0]), int(first[1]))
        dist = bfs_distances(open_mask(maze), start)
        farthest = max(dist, key=dist.get)
        path_length = dist[farthest] + 1

        junction_ratio = (branch_points + dead_ends) / open_cells
        path_ratio = path_length / open_cells
        score = round(100.0 * (0.5 * junction_ratio + 0.5 * path_ratio), 2)

        if score < DIFFICULTY_EASY_LIMIT:
            level = "Easy"
        elif score < DIFFICULTY_MEDIUM_LIMIT:
            level = "Medium"
        else:
            level = "Hard"

        statistics = {
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "shape": [int(maze.shape[0]), int(maze.shape[1])],
        }
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty_level": level,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": statistics,
        }
