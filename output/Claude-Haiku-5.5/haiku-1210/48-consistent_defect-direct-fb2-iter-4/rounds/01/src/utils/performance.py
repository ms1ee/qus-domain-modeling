"""Performance analysis: algorithm benchmarking and maze complexity scoring."""

import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import check_endpoints, check_point, ensure_maze_array, farthest_open_cell
from config import DEFAULT_ITERATIONS, DIFFICULTY_LEVELS, PATH_VALUE, SUPPORTED_SOLVERS
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case for stack and visited set; typically O(depth) stack usage",
    "bfs": "O(V) for the queue, parent map and visited set",
    "astar": "O(V) for the open heap, g-score map and closed set",
}


class PerformanceAnalyzer:
    """Benchmark pathfinding algorithms and evaluate maze complexity."""

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: int = DEFAULT_ITERATIONS,
    ) -> Dict[str, Any]:
        """Compare time, explored nodes, memory and path length of algorithms.

        Returns ``success``, ``error``, ``results`` (per-algorithm statistics),
        ``comparison`` (side-by-side values), ``report`` (text table) and
        ``recommendations`` (list of str derived from the measured data).
        """
        try:
            arr = ensure_maze_array(maze_matrix)
            start, end = check_endpoints(arr, start_point, end_point)
        except ValueError as exc:
            return self._error(str(exc))

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._error(f"iterations must be a positive integer, got {iterations!r}")

        if algorithms is None:
            algorithms = list(SUPPORTED_SOLVERS)
        elif isinstance(algorithms, str):
            algorithms = [algorithms]
        names: List[str] = []
        for algo in algorithms:
            key = algo.strip().lower() if isinstance(algo, str) else ""
            if key not in SUPPORTED_SOLVERS:
                return self._error(f"unsupported algorithm {algo!r}; choose from {', '.join(SUPPORTED_SOLVERS)}")
            if key not in names:
                names.append(key)
        if not names:
            return self._error("no algorithms specified for comparison")

        results = {name: self._benchmark(arr, start, end, name, int(iterations)) for name in names}
        failed = [name for name, res in results.items() if res.get("error")]
        if failed:
            return self._error(f"benchmark failed for: {', '.join(failed)}")

        comparison = {
            "time_mean_seconds": {n: results[n]["time"]["mean"] for n in names},
            "explored_nodes_mean": {n: results[n]["explored_nodes"]["mean"] for n in names},
            "path_length": {n: results[n]["path_length"] for n in names},
            "peak_memory_bytes": {n: results[n]["peak_memory_bytes"] for n in names},
        }
        recommendations = self._recommendations(results)
        report = self._report(arr, start, end, int(iterations), results)

        return {
            "success": True,
            "error": None,
            "start_point": start,
            "end_point": end,
            "iterations": int(iterations),
            "maze_shape": list(arr.shape),
            "results": results,
            "comparison": comparison,
            "report": report,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Evaluate maze complexity.

        The complexity score is the shortest-path length as a percentage of
        the open (path) cells, so solutions that wind through a small open
        area score higher. Branch points (3+ open neighbours) and dead ends
        (exactly 1 open neighbour) are reported as statistics only.
        """
        try:
            arr = ensure_maze_array(maze_matrix)
            open_mask = arr == PATH_VALUE
            open_cells = int(open_mask.sum())
            if open_cells == 0:
                raise ValueError("maze contains no path cells")
            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start_point = [int(first[0]), int(first[1])]
            start = check_point(arr, start_point, "start_point")
            if end_point is None:
                end_point = farthest_open_cell(arr, start)
            start, end = check_endpoints(arr, start, end_point)
        except ValueError as exc:
            return self._complexity_error(str(exc))

        solution = BFSSolver().solve(arr, start, end)
        reachable = bool(solution["found_solution"])
        path_length = int(solution["path_length"])

        padded = np.pad(open_mask.astype(np.int32), 1)
        neighbours = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.sum(open_mask & (neighbours >= 3)))
        dead_ends = int(np.sum(open_mask & (neighbours == 1)))

        if reachable:
            score = round(100.0 * path_length / open_cells, 2)
            difficulty = self._difficulty(score)
        else:
            score = 0.0
            difficulty = "Unreachable"

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": {
                "path_length": path_length,
                "open_cells": open_cells,
                "total_cells": int(arr.size),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "reachable": reachable,
                "start_point": start,
                "end_point": end,
            },
        }

    def _benchmark(self, arr: np.ndarray, start, end, name: str, iterations: int) -> Dict[str, Any]:
        finder = PathFinder()

        # Peak memory from one traced run.
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        first = finder.solve(name, arr, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()

        if first.get("error"):
            return {"algorithm": name, "error": first["error"]}

        times = []
        explored = []
        for _ in range(iterations):
            res = finder.solve(name, arr, start, end)
            if res.get("error"):
                return {"algorithm": name, "error": res["error"]}
            times.append(res["search_time"])
            explored.append(res["explored_nodes_count"])

        time_arr = np.asarray(times, dtype=np.float64)
        explored_arr = np.asarray(explored, dtype=np.float64)
        return {
            "algorithm": name,
            "found_solution": bool(first["found_solution"]),
            "path_length": int(first["path_length"]),
            "explored_nodes": {
                "mean": float(explored_arr.mean()),
                "min": int(explored_arr.min()),
                "max": int(explored_arr.max()),
            },
            "time": {
                "mean": float(time_arr.mean()),
                "min": float(time_arr.min()),
                "max": float(time_arr.max()),
                "std": float(time_arr.std()),
            },
            "peak_memory_bytes": int(peak),
            "space_complexity": SPACE_COMPLEXITY[name],
            "error": None,
        }

    @staticmethod
    def _recommendations(results: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return [
                "No algorithm found a path between the start and end points; "
                "check that the maze is connected or choose different endpoints."
            ]
        missing = sorted(set(results) - set(found))
        if missing:
            recs.append(f"No path was found by: {', '.join(missing)}.")

        best_len = min(r["path_length"] for r in found.values())
        optimal = sorted(n for n, r in found.items() if r["path_length"] == best_len)
        recs.append(f"Shortest path length observed: {best_len} cells, found by {', '.join(optimal)}.")

        if "dfs" in found and found["dfs"]["path_length"] > best_len:
            extra = found["dfs"]["path_length"] - best_len
            recs.append(
                f"DFS returned a path {extra} cells longer than the shortest path; use BFS or A* "
                "when path optimality matters, and DFS when any valid path is enough and memory is tight."
            )
        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["explored_nodes"]["mean"]
            astar_explored = found["astar"]["explored_nodes"]["mean"]
            if bfs_explored > 0:
                ratio = astar_explored / bfs_explored
                if ratio <= 0.8:
                    recs.append(
                        f"A* explored {ratio * 100:.1f}% of the nodes BFS explored while returning a path "
                        "of the same length; A* is recommended for larger or more complex mazes."
                    )
                else:
                    recs.append(
                        f"A* explored {ratio * 100:.1f}% of the nodes BFS explored on this maze; the "
                        "heuristic saves little here, so BFS is adequate for small mazes."
                    )
        if any(n in optimal for n in ("bfs", "astar")):
            recs.append("BFS and A* guarantee the shortest path, which makes them suitable for multi-path mazes.")

        fastest = min(found, key=lambda n: found[n]["time"]["mean"])
        recs.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({found[fastest]['time']['mean']:.6f} s) on this maze."
        )
        fewest = min(found, key=lambda n: found[n]["explored_nodes"]["mean"])
        recs.append(
            f"{fewest.upper()} explored the fewest nodes "
            f"({found[fewest]['explored_nodes']['mean']:.1f} on average)."
        )
        leanest = min(found, key=lambda n: found[n]["peak_memory_bytes"])
        recs.append(
            f"{leanest.upper()} used the least peak memory "
            f"({found[leanest]['peak_memory_bytes'] / 1024.0:.1f} KB)."
        )
        return recs

    @staticmethod
    def _report(arr: np.ndarray, start, end, iterations: int, results: Dict[str, Dict[str, Any]]) -> str:
        lines = [
            "Algorithm comparison report",
            f"Maze shape: {arr.shape[0]}x{arr.shape[1]}",
            f"Start: {start}  End: {end}  Iterations: {iterations}",
            "",
            f"{'Algorithm':<10}{'Found':<7}{'Path len':<10}{'Explored':<12}{'Mean time (s)':<16}{'Peak mem (KB)':<14}",
        ]
        for name, res in results.items():
            lines.append(
                f"{name:<10}{str(res['found_solution']):<7}{res['path_length']:<10}"
                f"{res['explored_nodes']['mean']:<12.1f}{res['time']['mean']:<16.6f}"
                f"{res['peak_memory_bytes'] / 1024.0:<14.1f}"
            )
        return "\n".join(lines)

    @staticmethod
    def _difficulty(score: float) -> str:
        for threshold, label in DIFFICULTY_LEVELS:
            if score >= threshold:
                return label
        return DIFFICULTY_LEVELS[-1][1]

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "results": {},
            "comparison": {},
            "report": "",
            "recommendations": [],
        }

    @staticmethod
    def _complexity_error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "difficulty": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "statistics": {},
        }
