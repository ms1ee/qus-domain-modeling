"""Performance comparison and complexity evaluation of mazes."""

import math
import tracemalloc

import numpy as np

from algorithms.common import as_maze_array, bfs_distances, check_endpoints, check_point
from config import CONFIG
from path_finder import PathFinder


ALGORITHM_INFO = {
    "dfs": {
        "name": "DFS",
        "time": "O(V + E)",
        "space": "O(V) for the stack and visited map",
        "traits": "low memory usage, quick single-path discovery, path is not guaranteed to be shortest",
    },
    "bfs": {
        "name": "BFS",
        "time": "O(V + E)",
        "space": "O(V) for the queue, visited map and parent map",
        "traits": "guarantees the shortest path, suitable for multi-path mazes",
    },
    "astar": {
        "name": "A*",
        "time": "O(E log V)",
        "space": "O(V) for the open set, g-scores and parent map",
        "traits": "guarantees an optimal path with heuristic guidance, fewer expansions on larger complex mazes",
    },
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Benchmark several pathfinding algorithms on the same maze.

        Args:
            maze_matrix: 2-D maze.
            start_point: [row, col].
            end_point: [row, col].
            algorithms: list of algorithm names (default: dfs, bfs, astar).
            iterations: number of timed repetitions (default from config).

        Returns:
            dict with success, error, iterations, results (per algorithm statistics),
            report (text table), and recommendations (list of str).
        """
        try:
            maze = as_maze_array(maze_matrix)
            start, end = check_endpoints(maze, start_point, end_point)
            algos = self._normalize_algorithms(algorithms)
            iters = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "iterations": 0,
                "results": {},
                "report": "",
                "recommendations": [],
            }

        results = {}
        for name in algos:
            results[name] = self._benchmark(name, maze, start, end, iters)

        recommendations = self._recommend(results)
        report = self._format_report(maze, start, end, iters, results)
        return {
            "success": True,
            "error": None,
            "iterations": iters,
            "results": results,
            "report": report,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        Path length is the shortest path between start and end (end defaults to the
        cell farthest from start). Branch points are open cells with 3 or more open
        neighbours; dead ends are open cells with exactly one open neighbour.

        Complexity score = 100 * (branch_points + dead_ends) / open_cells * factor,
        where factor = reference_size / sqrt(rows * cols). The factor reduces the score
        of larger mazes so that decision density is compared on a common scale.

        Returns:
            dict with success, error, complexity_score, difficulty_level (also under
            the key "difficulty"), path_length, branch_points, dead_ends at top level,
            and a nested "statistics" dictionary with the same values plus size info.
        """
        try:
            maze = as_maze_array(maze_matrix)
            open_mask = maze != 0
            if not open_mask.any():
                raise ValueError("maze has no open cells")

            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = check_point(maze, start_point, "start_point")

            distances = bfs_distances(maze, start)
            if end_point is None:
                end = max(distances, key=lambda p: distances[p])
            else:
                end = check_point(maze, end_point, "end_point")
                if end not in distances:
                    raise ValueError(f"end point {list(end)} is not reachable from start point {list(start)}")
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": None,
                "difficulty_level": None,
                "difficulty": None,
                "path_length": 0,
                "branch_points": 0,
                "dead_ends": 0,
                "statistics": {},
            }

        degree = self._open_degree(open_mask)
        branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))
        open_cells = int(open_mask.sum())
        rows, cols = maze.shape

        density = (branch_points + dead_ends) / open_cells
        reference = float(CONFIG.get("complexity_reference_size", 10))
        size_factor = reference / math.sqrt(rows * cols)
        score = min(100.0, 100.0 * density * size_factor)
        level = self._difficulty_level(score)
        path_length = distances[end] + 1

        return {
            "success": True,
            "error": None,
            "complexity_score": round(score, 2),
            "difficulty_level": level,
            "difficulty": level,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "maze_shape": [rows, cols],
                "start_point": [int(start[0]), int(start[1])],
                "end_point": [int(end[0]), int(end[1])],
            },
        }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _open_degree(open_mask):
        """Count open 4-neighbours for every cell."""
        open_int = open_mask.astype(np.int64)
        degree = np.zeros(open_mask.shape, dtype=np.int64)
        degree[1:, :] += open_int[:-1, :]
        degree[:-1, :] += open_int[1:, :]
        degree[:, 1:] += open_int[:, :-1]
        degree[:, :-1] += open_int[:, 1:]
        return degree

    @staticmethod
    def _difficulty_level(score):
        thresholds = CONFIG.get("difficulty_thresholds", {"easy": 10.0, "medium": 25.0, "hard": 50.0})
        if score < thresholds["easy"]:
            return "Easy"
        if score < thresholds["medium"]:
            return "Medium"
        if score < thresholds["hard"]:
            return "Hard"
        return "Expert"

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            algorithms = CONFIG.get("default_algorithms", ["dfs", "bfs", "astar"])
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            raise TypeError("algorithms must be a list of algorithm names")
        names = []
        for item in algorithms:
            if not isinstance(item, str):
                raise TypeError(f"algorithm names must be strings, got {type(item).__name__}")
            name = item.strip().lower()
            if name not in PathFinder.ALGORITHMS:
                raise ValueError(f"unsupported algorithm '{item}'; choose from {', '.join(PathFinder.ALGORITHMS)}")
            if name not in names:
                names.append(name)
        if not names:
            raise ValueError("at least one algorithm must be specified")
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if iterations is None:
            iterations = CONFIG.get("default_iterations", 3)
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        max_iter = int(CONFIG.get("max_iterations", 1000))
        if iterations < 1 or iterations > max_iter:
            raise ValueError(f"iterations must be between 1 and {max_iter}, got {iterations}")
        return int(iterations)

    def _benchmark(self, name, maze, start, end, iterations):
        times = []
        last = None
        for _ in range(iterations):
            res = self._finder.solve(name, maze, start, end)
            if res.get("error"):
                return {"name": ALGORITHM_INFO[name]["name"], "error": res["error"]}
            times.append(res["search_time"])
            last = res

        arr = np.asarray(times, dtype=float)
        return {
            "name": ALGORITHM_INFO[name]["name"],
            "error": None,
            "found_solution": last["found_solution"],
            "path_length": last["path_length"],
            "explored_nodes_count": last["explored_nodes_count"],
            "avg_search_time": float(arr.mean()),
            "min_search_time": float(arr.min()),
            "max_search_time": float(arr.max()),
            "std_search_time": float(arr.std()),
            "peak_memory_bytes": self._measure_peak_memory(name, maze, start, end),
            "time_complexity": ALGORITHM_INFO[name]["time"],
            "space_complexity": ALGORITHM_INFO[name]["space"],
            "characteristics": ALGORITHM_INFO[name]["traits"],
        }

    def _measure_peak_memory(self, name, maze, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            self._finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _recommend(results):
        valid = {
            key: res for key, res in results.items()
            if res.get("error") is None and res["found_solution"]
        }
        if not valid:
            return [
                "No algorithm found a path between the start and end points; "
                "verify maze connectivity with MazeValidator."
            ]

        recs = []
        min_len = min(res["path_length"] for res in valid.values())
        optimal = [key for key, res in valid.items() if res["path_length"] == min_len]
        optimal_names = ", ".join(valid[key]["name"] for key in optimal)
        recs.append(
            f"Shortest path: the optimal path length is {min_len} cells, found by {optimal_names}. "
            f"Algorithms that guarantee the shortest path (BFS and A*) are recommended when path "
            f"optimality matters."
        )

        if "bfs" in valid:
            bfs = valid["bfs"]
            recs.append(
                f"BFS is recommended for finding the shortest path in multi-path mazes; it explored "
                f"{bfs['explored_nodes_count']} nodes with path length {bfs['path_length']}."
            )

        if "astar" in valid:
            astar = valid["astar"]
            if "bfs" in valid and valid["bfs"]["explored_nodes_count"] > 0:
                ratio = astar["explored_nodes_count"] / valid["bfs"]["explored_nodes_count"]
                recs.append(
                    f"A* is recommended for complex mazes: with its heuristic it explored "
                    f"{astar['explored_nodes_count']} nodes ({ratio * 100:.1f}% of BFS) while returning an "
                    f"optimal path of the same length."
                )
            else:
                recs.append(
                    f"A* is recommended for complex mazes: it returns an optimal path while using a "
                    f"heuristic to guide the search ({astar['explored_nodes_count']} nodes explored)."
                )

        fastest = min(valid, key=lambda k: valid[k]["avg_search_time"])
        recs.append(
            f"{valid[fastest]['name']} had the lowest average search time "
            f"({valid[fastest]['avg_search_time']:.6f} s) on this maze."
        )

        if "dfs" in valid:
            dfs = valid["dfs"]
            if dfs["path_length"] > min_len and min_len > 0:
                extra = (dfs["path_length"] - min_len) / min_len * 100
                recs.append(
                    f"DFS is suitable for memory-constrained, single-path scenarios; its path is "
                    f"{extra:.1f}% longer than optimal."
                )
            else:
                recs.append(
                    "DFS is suitable for memory-constrained, single-path scenarios; it is not guaranteed "
                    "to find the shortest path."
                )

        least_memory = min(valid, key=lambda k: valid[k]["peak_memory_bytes"])
        recs.append(
            f"{valid[least_memory]['name']} used the least peak memory "
            f"({valid[least_memory]['peak_memory_bytes']} bytes)."
        )

        missing = [results[k]["name"] for k in results if k not in valid]
        if missing:
            recs.append(f"No path found by: {', '.join(missing)}.")
        return recs

    @staticmethod
    def _format_report(maze, start, end, iterations, results):
        lines = [
            f"Maze shape: {maze.shape[0]}x{maze.shape[1]}, start: {list(start)}, end: {list(end)}, "
            f"iterations: {iterations}",
            f"{'Algorithm':<10}{'Found':<7}{'PathLen':<9}{'Explored':<10}{'AvgTime(s)':<14}"
            f"{'StdTime(s)':<14}{'PeakMem(B)':<12}",
        ]
        for key, res in results.items():
            if res.get("error"):
                lines.append(f"{res['name']:<10}error: {res['error']}")
                continue
            lines.append(
                f"{res['name']:<10}{str(res['found_solution']):<7}{res['path_length']:<9}"
                f"{res['explored_nodes_count']:<10}{res['avg_search_time']:<14.6f}"
                f"{res['std_search_time']:<14.6f}{res['peak_memory_bytes']:<12}"
            )
        return "\n".join(lines)
