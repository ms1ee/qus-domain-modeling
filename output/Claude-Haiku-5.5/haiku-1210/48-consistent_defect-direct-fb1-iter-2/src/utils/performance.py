"""Algorithm performance comparison and maze complexity evaluation."""

import statistics
import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

import config
from algorithms.common import (
    DIRECTIONS,
    PATH_VALUE,
    bfs_distances,
    check_maze_matrix,
    normalize_solver_name,
    parse_point,
    prepare_search,
)
from path_finder import PathFinder

SPACE_COMPLEXITY: Dict[str, str] = {
    "dfs": "O(V) worst case: visited set plus explicit path stack; does not guarantee shortest path",
    "bfs": "O(V) worst case: visited set plus queue; guarantees shortest path",
    "astar": "O(V) worst case: open heap plus closed set; guarantees optimal path with consistent heuristic",
}


class ComplexityEvaluator:
    """Scores maze complexity from path length, branch points and dead ends."""

    def evaluate(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate a maze.

        Start defaults to the top-left path cell (or the first path cell found),
        end defaults to the last path cell in row-major order.

        Returns:
            dict with success, complexity_score, difficulty, path_length,
            branch_points, dead_ends and a statistics sub-dictionary.
        """
        try:
            m = check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc)}

        rows, cols = m.shape
        grid = passable_cells = (m == PATH_VALUE)
        cells = [(r, c) for r in range(rows) for c in range(cols) if grid[r, c]]
        if not cells:
            return {"success": False, "error": "maze contains no path cells"}

        branch_points = 0
        dead_ends = 0
        for r, c in cells:
            degree = 0
            for dr, dc in DIRECTIONS:
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and grid[nr, nc]:
                    degree += 1
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        grid_list = grid.tolist()
        start = (0, 0) if grid[0, 0] else cells[0]
        end = cells[-1]
        dist = bfs_distances(grid_list, rows, cols, start)
        end_reachable = end in dist
        if end_reachable:
            path_length = dist[end]
        else:
            end = max(dist, key=dist.get)
            path_length = dist[end]

        raw = branch_points + dead_ends + path_length
        penalty = min(1.0, config.COMPLEXITY_NORMALIZATION_SIZE / max(rows, cols))
        score = min(100.0, 100.0 * raw / (rows * cols) * penalty)
        score = round(score, 2)

        difficulty = config.DIFFICULTY_TOP_LEVEL
        for threshold, label in config.DIFFICULTY_THRESHOLDS:
            if score < threshold:
                difficulty = label
                break

        statistics_info = {
            "maze_shape": [rows, cols],
            "passable_cells": len(cells),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "end_reachable": end_reachable,
        }
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": statistics_info,
        }


class PerformanceAnalyzer:
    """Compares DFS, BFS and A* on a maze and produces recommendations."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self.path_finder = path_finder or PathFinder()
        self.complexity = ComplexityEvaluator()

    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Delegate to ComplexityEvaluator.evaluate."""
        return self.complexity.evaluate(maze_matrix)

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Benchmark the requested algorithms on one maze.

        Returns:
            dict with success, error, per-algorithm results, comparison summary,
            space complexity notes and a list of recommendations (key 'recommendations').
        """
        if algorithms is None:
            algorithms = list(config.DEFAULT_ALGORITHMS)
        if iterations is None:
            iterations = config.DEFAULT_ITERATIONS
        try:
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
                raise TypeError("iterations must be a positive integer")
            if iterations < 1:
                raise ValueError("iterations must be a positive integer")
            if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
                raise TypeError("algorithms must be a list of algorithm names")
            if not algorithms:
                raise ValueError("algorithms must not be empty")
            names: List[str] = []
            for name in algorithms:
                key = normalize_solver_name(name)
                if key not in names:
                    names.append(key)
            m = check_maze_matrix(maze_matrix)
            _, rows, cols, start, end = prepare_search(m, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "recommendations": []}

        results: Dict[str, Dict[str, Any]] = {}
        for name in names:
            results[name] = self._benchmark(name, m, start, end, int(iterations))

        report = {
            "success": True,
            "error": None,
            "maze_shape": [rows, cols],
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "iterations": int(iterations),
            "algorithms": results,
            "comparison": self._comparison(results),
        }
        report["recommendations"] = self._recommend(results)
        return report

    def _benchmark(self, name: str, maze: Any, start, end, iterations: int) -> Dict[str, Any]:
        times: List[float] = []
        last: Dict[str, Any] = {}
        for _ in range(iterations):
            res = self.path_finder.solve(name, maze, start, end)
            if not res.get("success"):
                return {"success": False, "error": res.get("error"), "algorithm": name}
            times.append(res["search_time"])
            last = res

        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self.path_finder.solve(name, maze, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()

        return {
            "success": True,
            "error": None,
            "algorithm": name,
            "found_solution": last["found_solution"],
            "search_time": {
                "mean_seconds": statistics.mean(times),
                "stdev_seconds": statistics.stdev(times) if len(times) > 1 else 0.0,
                "min_seconds": min(times),
                "max_seconds": max(times),
            },
            "explored_nodes_count": last["explored_nodes_count"],
            "path_length": last["path_length"],
            "space_complexity": {
                "theoretical": SPACE_COMPLEXITY[name],
                "peak_memory_bytes": int(peak),
            },
        }

    @staticmethod
    def _comparison(results: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        found = {n: r for n, r in results.items() if r.get("success") and r["found_solution"]}
        if not found:
            return {"fastest": None, "fewest_explored": None, "shortest_path": None}
        return {
            "fastest": min(found, key=lambda n: found[n]["search_time"]["mean_seconds"]),
            "fewest_explored": min(found, key=lambda n: found[n]["explored_nodes_count"]),
            "shortest_path": min(found, key=lambda n: found[n]["path_length"]),
        }

    @staticmethod
    def _recommend(results: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        usable = {n: r for n, r in results.items() if r.get("success")}
        if not usable:
            return ["No algorithm completed successfully; check the maze and endpoints."]
        found = {n: r for n, r in usable.items() if r["found_solution"]}
        if not found:
            return ["No algorithm found a path between start and end; the maze is likely disconnected."]

        shortest = min(r["path_length"] for r in found.values())
        optimal = sorted(n for n, r in found.items() if r["path_length"] == shortest)
        recs.append(
            f"Shortest path length is {shortest} (found by {', '.join(optimal)}); "
            "BFS and A* guarantee shortest paths."
        )
        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            extra = found["dfs"]["path_length"] - shortest
            recs.append(
                f"DFS path is {extra} steps longer than optimal; DFS suits single-path mazes "
                "where any path is acceptable and memory is tight."
            )

        fastest = min(found, key=lambda n: found[n]["search_time"]["mean_seconds"])
        recs.append(
            f"Fastest mean search time: {fastest} "
            f"({found[fastest]['search_time']['mean_seconds'] * 1000:.3f} ms)."
        )

        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["explored_nodes_count"]
            astar_explored = found["astar"]["explored_nodes_count"]
            ratio = astar_explored / bfs_explored if bfs_explored else 1.0
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored while returning a path of "
                    "equal length; A* is recommended for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio:.0%} of BFS's nodes on this maze; the heuristic offers "
                    "little advantage here, so BFS is a simple optimal choice for small, simple mazes."
                )

        mem = {n: found[n]["space_complexity"]["peak_memory_bytes"] for n in found}
        least = min(mem, key=mem.get)
        recs.append(f"Lowest peak memory: {least} ({mem[least]} bytes).")

        choice = min(
            optimal,
            key=lambda n: (found[n]["explored_nodes_count"], found[n]["search_time"]["mean_seconds"]),
        )
        recs.append(
            f"Recommended algorithm for this maze: {choice} "
            "(fewest explored nodes among shortest-path solvers)."
        )
        return recs
