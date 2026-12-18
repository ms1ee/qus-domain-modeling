"""Algorithm performance comparison and maze complexity evaluation."""

import math
import numbers

import numpy as np

from algorithms.common import (
    as_maze_array,
    bfs_distances,
    check_point_in_maze,
    normalize_algorithm,
)
from config import (
    COMPLEXITY_SCALE,
    DEFAULT_DIFFICULTY,
    DIFFICULTY_THRESHOLDS,
    PATH_VALUE,
    SOLVING_ALGORITHMS,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmark pathfinding algorithms and evaluate maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run the given algorithms repeatedly on the same maze and compare them.

        Args:
            maze_matrix: maze array.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of algorithm names ("dfs", "bfs", "astar").
            iterations: positive integer number of runs per algorithm.

        Returns:
            dict with success, error, maze_shape, start_point, end_point, iterations,
            results (per-algorithm statistics), comparison (fastest, fewest explored,
            shortest path, etc.) and recommendations (list of str).
        """
        def fail(msg):
            return {"success": False, "error": msg, "results": {}, "comparison": {},
                    "recommendations": []}

        try:
            maze = as_maze_array(maze_matrix)
            start = check_point_in_maze(maze, start_point, "start_point")
            end = check_point_in_maze(maze, end_point, "end_point")
            if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
                raise ValueError("algorithms must be a non-empty list of algorithm names")
            names = []
            for algo in algorithms:
                key = normalize_algorithm(algo, SOLVING_ALGORITHMS)
                if key not in names:
                    names.append(key)
            if isinstance(iterations, bool) or not isinstance(iterations, numbers.Integral) \
                    or iterations < 1:
                raise ValueError("iterations must be a positive integer")
        except ValueError as exc:
            return fail(str(exc))

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                res = self._finder.solve(name, maze, start, end)
                if not res["success"]:
                    return fail(res["error"])
                times.append(res["search_time"])
                last = res
            results[name] = {
                "algorithm": name,
                "found_solution": last["found_solution"],
                "path_length": last["path_length"],
                "explored_nodes_count": last["explored_nodes_count"],
                "avg_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "total_time": float(np.sum(times)),
            }

        found = [n for n in names if results[n]["found_solution"]]
        comparison = {
            "path_length": {n: results[n]["path_length"] for n in names},
            "explored_nodes": {n: results[n]["explored_nodes_count"] for n in names},
            "avg_time": {n: results[n]["avg_time"] for n in names},
            "fastest": None,
            "fewest_explored": None,
            "shortest_path": [],
        }
        if found:
            comparison["fastest"] = min(found, key=lambda n: results[n]["avg_time"])
            comparison["fewest_explored"] = min(
                found, key=lambda n: results[n]["explored_nodes_count"])
            shortest_len = min(results[n]["path_length"] for n in found)
            comparison["shortest_path"] = [
                n for n in found if results[n]["path_length"] == shortest_len]

        return {
            "success": True,
            "error": None,
            "maze_shape": list(maze.shape),
            "start_point": start,
            "end_point": end,
            "iterations": int(iterations),
            "results": results,
            "comparison": comparison,
            "recommendations": self._recommendations(results, names),
        }

    @staticmethod
    def _recommendations(results, names):
        """Build human-readable recommendations from benchmark results."""
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            return ["No algorithm found a path between start_point and end_point; "
                    "check that the maze is connected."]
        recs = []
        missing = [n for n in names if n not in found]
        if missing:
            recs.append(f"Algorithms {', '.join(missing)} did not find a path.")

        shortest = min(results[n]["path_length"] for n in found)
        optimal = [n for n in found if results[n]["path_length"] == shortest]

        if "bfs" in found and "astar" in found and results["bfs"]["explored_nodes_count"] > 0:
            ratio = results["astar"]["explored_nodes_count"] / results["bfs"]["explored_nodes_count"]
            recs.append(
                f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS "
                f"(path length {results['astar']['path_length']}).")

        if "dfs" in found and results["dfs"]["path_length"] > shortest:
            recs.append(
                f"DFS path length {results['dfs']['path_length']} is longer than the optimal "
                f"{shortest}; use DFS for quick feasibility checks or when memory is limited.")

        best = min(optimal, key=lambda n: results[n]["avg_time"])
        recs.append(f"Recommended algorithm: {best} (optimal path length {shortest}).")
        if best == "astar":
            recs.append("A* gives optimal paths with heuristic-guided search; "
                        "best for large or complex mazes.")
        elif best == "bfs":
            recs.append("BFS guarantees the shortest path with simple logic; "
                        "suitable for small or multi-path mazes.")

        fastest = min(found, key=lambda n: results[n]["avg_time"])
        recs.append(f"Fastest measured algorithm: {fastest}.")
        return recs

    def evaluate_complexity(self, maze_matrix):
        """Evaluate structural complexity of a maze.

        The path is measured between the first open cell (row-major) and the open cell
        farthest from it. Complexity score = 100 * (1 - exp(-raw / COMPLEXITY_SCALE)),
        where raw = path_length + 2 * dead_ends + 1.5 * branch_points.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics.
        """
        try:
            maze = as_maze_array(maze_matrix)
        except ValueError as exc:
            return {"success": False, "error": str(exc), "complexity_score": None,
                    "difficulty": None, "statistics": {}}

        open_mask = maze == PATH_VALUE
        open_cells = int(np.sum(open_mask))
        if open_cells == 0:
            return {"success": False, "error": "maze contains no open (path) cells",
                    "complexity_score": None, "difficulty": None, "statistics": {}}

        rows, cols = maze.shape
        padded = np.pad(open_mask.astype(np.int64), 1)
        neighbor_count = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                          + padded[1:-1, :-2] + padded[1:-1, 2:])
        neighbor_count = neighbor_count * open_mask
        dead_ends = int(np.sum(open_mask & (neighbor_count == 1)))
        branch_points = int(np.sum(open_mask & (neighbor_count >= 3)))
        corridor_cells = int(np.sum(open_mask & (neighbor_count == 2)))

        flat_index = int(np.argmax(open_mask))
        sr, sc = divmod(flat_index, cols)
        start = [sr, sc]
        dist = bfs_distances(maze, start)
        far = np.unravel_index(int(np.argmax(dist)), dist.shape)
        end = [int(far[0]), int(far[1])]
        path_length = int(dist[far[0], far[1]]) + 1

        raw = path_length + 2.0 * dead_ends + 1.5 * branch_points
        score = round(100.0 * (1.0 - math.exp(-raw / COMPLEXITY_SCALE)), 2)

        difficulty = DEFAULT_DIFFICULTY
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score < threshold:
                difficulty = label
                break

        total_cells = rows * cols
        statistics = {
            "rows": int(rows),
            "cols": int(cols),
            "open_cells": open_cells,
            "wall_cells": int(total_cells - open_cells),
            "wall_ratio": round((total_cells - open_cells) / total_cells, 4),
            "path_length": path_length,
            "path_start": start,
            "path_end": end,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "corridor_cells": corridor_cells,
            "raw_complexity": round(raw, 2),
        }
        return {"success": True, "error": None, "complexity_score": score,
                "difficulty": difficulty, "statistics": statistics}
