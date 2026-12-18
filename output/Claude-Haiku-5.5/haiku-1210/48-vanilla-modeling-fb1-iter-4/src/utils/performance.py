"""Algorithm performance comparison and maze complexity evaluation."""

import time  # noqa: F401  (kept for timing extensions)
import tracemalloc

import numpy as np

from algorithms._common import (
    build_result,  # noqa: F401
    check_maze_matrix,
    iter_neighbors,
    validate_endpoints,
)
from algorithms.bfs_solver import BFSSolver
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst-case: stack and parent map hold at most every cell once",
    "bfs": "O(V) worst-case: queue and parent map hold each cell at most once",
    "astar": "O(V) map storage plus O(V log V) worst-case priority-queue entries",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations=5):
        self.iterations = iterations
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Run each algorithm repeatedly and build a comparison report.

        Returns dict with keys: success, time_statistics, explored_nodes,
        path_lengths, space_complexity, recommendations (list[str]), report, error.
        """
        try:
            maze, start, end = validate_endpoints(maze_matrix, start_point, end_point)
            names = self._normalize_algorithms(algorithms)
            runs = self._check_iterations(self.iterations if iterations is None else iterations)
        except ValueError as exc:
            return self._error(str(exc))

        stats = {}
        for name in names:
            times = []
            explored = []
            last = None
            for _ in range(runs):
                result = self.finder.solve(name, maze, start, end)
                if result["error"]:
                    return self._error(result["error"])
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
                last = result
            peak = self._peak_memory(name, maze, start, end)
            stats[name] = {
                "found_solution": bool(last["found_solution"]),
                "mean_time": float(sum(times) / len(times)),
                "min_time": float(min(times)),
                "max_time": float(max(times)),
                "mean_explored": float(sum(explored) / len(explored)),
                "path_length": int(last["path_length"]),
                "peak_memory_bytes": int(peak),
            }

        recommendations = self._recommendations(stats)
        report = self._format_report(stats, runs)

        return {
            "success": True,
            "iterations": runs,
            "time_statistics": {
                n: {k: stats[n][k] for k in ("mean_time", "min_time", "max_time")} for n in names
            },
            "explored_nodes": {n: stats[n]["mean_explored"] for n in names},
            "path_lengths": {n: stats[n]["path_length"] for n in names},
            "space_complexity": {
                n: {"peak_memory_bytes": stats[n]["peak_memory_bytes"], "theoretical": SPACE_COMPLEXITY[n]}
                for n in names
            },
            "recommendations": recommendations,
            "report": report,
            "error": None,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        Returns dict with keys: success, complexity_score, path_length,
        branch_point_count, dead_end_count, difficulty_level, passable_cell_count,
        start_point, end_point, error.
        """
        try:
            maze = check_maze_matrix(maze_matrix)
        except ValueError as exc:
            return self._error(str(exc))

        coords = np.argwhere(maze == 0)
        if coords.size == 0:
            return self._error("maze has no passable cells")

        first = (int(coords[0][0]), int(coords[0][1]))
        last = (int(coords[-1][0]), int(coords[-1][1]))
        start = start_point if start_point is not None else first
        end = end_point if end_point is not None else last
        try:
            maze, start, end = validate_endpoints(maze, start, end)
        except ValueError as exc:
            return self._error(str(exc))

        path_result = BFSSolver().solve(maze, start, end)
        path_length = path_result["path_length"]

        branch_count = 0
        dead_end_count = 0
        for r, c in coords:
            degree = len(list(iter_neighbors(maze, (int(r), int(c)))))
            if degree >= 3:
                branch_count += 1
            elif degree == 1:
                dead_end_count += 1

        score = round(
            0.5 * path_length + 0.3 * branch_count + 0.2 * dead_end_count, 2
        )
        if score < 25:
            level = "easy"
        elif score < 60:
            level = "medium"
        elif score < 120:
            level = "hard"
        else:
            level = "expert"

        return {
            "success": True,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_point_count": int(branch_count),
            "dead_end_count": int(dead_end_count),
            "difficulty_level": level,
            "passable_cell_count": int(len(coords)),
            "start_point": list(start),
            "end_point": list(end),
            "error": None,
        }

    def _peak_memory(self, name, maze, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self.finder.solve(name, maze, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
        return peak

    @staticmethod
    def _recommendations(stats):
        recs = []
        found = [n for n in stats if stats[n]["found_solution"]]
        if not found:
            return ["No algorithm found a path: check start/end points and maze connectivity."]

        fastest = min(found, key=lambda n: stats[n]["mean_time"])
        recs.append(
            f"{fastest.upper()} had the lowest mean search time; use it when fast response matters most."
        )

        shortest = min(stats[n]["path_length"] for n in found)
        optimal = [n for n in found if stats[n]["path_length"] == shortest]
        if "bfs" in optimal:
            recs.append(
                "BFS guarantees the shortest path; it is suitable for multi-path mazes where path optimality matters."
            )
        if "astar" in optimal:
            recs.append(
                "A* also returns an optimal path while using heuristic guidance; it is suitable for complex, large mazes."
            )
        if "bfs" in stats and "astar" in stats and stats["bfs"]["found_solution"] and stats["astar"]["found_solution"]:
            bfs_e = stats["bfs"]["mean_explored"]
            astar_e = stats["astar"]["mean_explored"]
            if bfs_e > 0 and astar_e < bfs_e:
                pct = 100.0 * astar_e / bfs_e
                recs.append(
                    f"A* explored {pct:.1f}% of the nodes BFS explored on this maze while keeping the same path length."
                )
            else:
                recs.append(
                    "On this maze A* did not reduce exploration relative to BFS; BFS is an adequate choice."
                )
        if "dfs" in stats and stats["dfs"]["found_solution"] and stats["dfs"]["path_length"] > shortest:
            recs.append(
                f"DFS path is {stats['dfs']['path_length'] - shortest} step(s) longer than the optimal "
                f"{shortest}; use DFS for single-path mazes or when only a valid path is needed."
            )
        low_mem = min(found, key=lambda n: stats[n]["peak_memory_bytes"])
        recs.append(f"{low_mem.upper()} used the least peak memory on this maze.")
        return recs

    @staticmethod
    def _format_report(stats, runs):
        lines = [
            "Algorithm performance comparison",
            f"Iterations per algorithm: {runs}",
            "",
            f"{'Algorithm':<10}{'MeanTime(s)':>14}{'Explored':>12}{'PathLen':>10}{'PeakMem(B)':>14}{'Found':>8}",
        ]
        for name, s in stats.items():
            lines.append(
                f"{name:<10}{s['mean_time']:>14.6f}{s['mean_explored']:>12.1f}"
                f"{s['path_length']:>10d}{s['peak_memory_bytes']:>14d}{str(s['found_solution']):>8}"
            )
        return "\n".join(lines)

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            items = list(SUPPORTED_ALGORITHMS)
        elif isinstance(algorithms, str):
            items = [algorithms]
        else:
            try:
                items = list(algorithms)
            except TypeError as exc:
                raise ValueError("algorithms must be a list of algorithm names") from exc
        names = []
        for item in items:
            if not isinstance(item, str) or item.strip().lower() not in SUPPORTED_ALGORITHMS:
                raise ValueError(
                    f"unsupported algorithm {item!r}; choose from {', '.join(SUPPORTED_ALGORITHMS)}"
                )
            key = item.strip().lower()
            if key not in names:
                names.append(key)
        if not names:
            raise ValueError("algorithms list must not be empty")
        return names

    @staticmethod
    def _check_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise ValueError(f"iterations must be an integer, got {iterations!r}")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "iterations": 0,
            "time_statistics": {},
            "explored_nodes": {},
            "path_lengths": {},
            "space_complexity": {},
            "recommendations": [],
            "report": "",
            "error": message,
        }
