"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from common import bfs_distances, check_maze_format, neighbors, normalize_point
from path_finder import PathFinder

THEORETICAL_COMPLEXITY = {
    "dfs": "time O(V+E), space O(V) for stack and parent map; path not guaranteed shortest",
    "bfs": "time O(V+E), space O(V) for queue and parent map; guaranteed shortest path",
    "astar": "time O(E log V) with consistent heuristic, space O(V); guaranteed optimal path",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self._path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=3):
        """Benchmark several algorithms on one maze.

        Returns:
            dict with success, results, time_comparison, explored_comparison,
            path_length_comparison, space_complexity, recommendations (list[str]).
        """

        def fail(message):
            return {"success": False, "error": message, "recommendations": []}

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return fail("iterations must be a positive integer")
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return fail("algorithms must be a non-empty list of algorithm names")

        keys = []
        for algorithm in algorithms:
            key = algorithm.lower() if isinstance(algorithm, str) else None
            if key not in PathFinder.SOLVERS:
                return fail(f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar")
            if key not in keys:
                keys.append(key)

        format_errors = check_maze_format(maze_matrix)
        if format_errors:
            return fail("; ".join(format_errors))
        try:
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
        except ValueError as exc:
            return fail(str(exc))

        results = {}
        for key in keys:
            stats = self._measure(key, maze_matrix, start, end, int(iterations))
            if "error" in stats:
                return fail(stats["error"])
            results[key] = stats

        time_comparison = {k: round(results[k]["avg_time"], 8) for k in keys}
        time_comparison["fastest"] = min(keys, key=lambda k: results[k]["avg_time"])

        explored_comparison = {k: results[k]["avg_explored_nodes"] for k in keys}
        explored_comparison["fewest_explored"] = min(
            keys, key=lambda k: results[k]["avg_explored_nodes"]
        )

        path_length_comparison = {k: results[k]["path_length"] for k in keys}
        found_keys = [k for k in keys if results[k]["found_solution"]]
        path_length_comparison["shortest"] = (
            min(found_keys, key=lambda k: results[k]["path_length"]) if found_keys else None
        )

        space_complexity = {
            k: {"peak_memory_bytes": results[k]["peak_memory_bytes"], "theoretical": THEORETICAL_COMPLEXITY[k]}
            for k in keys
        }

        return {
            "success": True,
            "error": None,
            "maze_shape": [int(maze_matrix.shape[0]), int(maze_matrix.shape[1])],
            "start_point": list(start),
            "end_point": list(end),
            "iterations": int(iterations),
            "results": results,
            "time_comparison": time_comparison,
            "explored_comparison": explored_comparison,
            "path_length_comparison": path_length_comparison,
            "space_complexity": space_complexity,
            "recommendations": self._recommendations(results, maze_matrix.shape),
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        Defaults: start is the first open cell in row-major order; end is the open
        cell farthest from the start (by BFS distance).

        Score = 0.4*path_length + 0.2*branch_points + 0.2*dead_ends + 0.2*open_cells.

        Returns:
            dict with success, complexity_score, path_length, branch_points,
            dead_ends, open_cells, difficulty, error.
        """

        def fail(message):
            return {"success": False, "error": message, "complexity_score": None, "difficulty": None}

        format_errors = check_maze_format(maze_matrix)
        if format_errors:
            return fail("; ".join(format_errors))
        open_positions = np.argwhere(maze_matrix == 0)
        if open_positions.size == 0:
            return fail("maze contains no open cells")

        try:
            if start_point is None:
                start = (int(open_positions[0][0]), int(open_positions[0][1]))
            else:
                start = normalize_point(start_point, "start_point")
                if maze_matrix[start] != 0 if 0 <= start[0] < maze_matrix.shape[0] and 0 <= start[1] < maze_matrix.shape[1] else True:
                    return fail("start_point must be an open in-bounds cell")
            distances = bfs_distances(maze_matrix, start)
            if end_point is None:
                end = max(distances, key=distances.get)
            else:
                end = normalize_point(end_point, "end_point")
                if end not in distances:
                    return fail("end_point is not reachable from start_point")
        except ValueError as exc:
            return fail(str(exc))

        path_length = distances[end] + 1
        branch_points = 0
        dead_ends = 0
        for row, col in open_positions:
            degree = sum(1 for nb in neighbors(maze_matrix.shape, (int(row), int(col))) if maze_matrix[nb] == 0)
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_cells = int(open_positions.shape[0])
        score = 0.4 * path_length + 0.2 * branch_points + 0.2 * dead_ends + 0.2 * open_cells
        score = round(float(score), 2)
        if score < 25:
            difficulty = "easy"
        elif score < 60:
            difficulty = "medium"
        elif score < 120:
            difficulty = "hard"
        else:
            difficulty = "expert"

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "open_cells": open_cells,
            "difficulty": difficulty,
            "start_point": list(start),
            "end_point": list(end),
        }

    def _measure(self, key, maze, start, end, iterations):
        """Run one algorithm several times, collecting timing and memory statistics."""
        was_tracing = tracemalloc.is_tracing()
        if was_tracing:
            tracemalloc.reset_peak()
        else:
            tracemalloc.start()
        first = self._path_finder.solve(key, maze, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()

        if first.get("error"):
            return {"error": first["error"]}

        runs = [first]
        for _ in range(iterations - 1):
            runs.append(self._path_finder.solve(key, maze, start, end))

        times = [r["search_time"] for r in runs]
        explored = [r["explored_nodes_count"] for r in runs]
        return {
            "found_solution": all(r["found_solution"] for r in runs),
            "path_length": int(first["path_length"]),
            "avg_time": float(sum(times) / len(times)),
            "min_time": float(min(times)),
            "max_time": float(max(times)),
            "avg_explored_nodes": float(sum(explored) / len(explored)),
            "peak_memory_bytes": int(peak),
            "iterations": iterations,
        }

    @staticmethod
    def _recommendations(results, shape):
        """Generate algorithm recommendations from measured performance data."""
        found = {k: v for k, v in results.items() if v["found_solution"]}
        if not found:
            return [
                "No algorithm found a path between start and end; verify that the maze "
                "is connected and that start and end are open cells."
            ]

        recs = []
        fastest = min(found, key=lambda k: found[k]["avg_time"])
        recs.append(
            f"Fastest on this {shape[0]}x{shape[1]} maze: {fastest.upper()} "
            f"({found[fastest]['avg_time']:.6f} s average)."
        )

        shortest_len = min(v["path_length"] for v in found.values())
        shortest_algs = [k for k, v in found.items() if v["path_length"] == shortest_len]
        recs.append(
            f"Shortest path length is {shortest_len} nodes, achieved by: "
            + ", ".join(a.upper() for a in shortest_algs) + "."
        )

        if "bfs" in found and "astar" in found:
            bfs_r, astar_r = found["bfs"], found["astar"]
            if bfs_r["path_length"] == astar_r["path_length"]:
                if bfs_r["avg_explored_nodes"] > 0 and astar_r["avg_explored_nodes"] < bfs_r["avg_explored_nodes"]:
                    reduction = 1 - astar_r["avg_explored_nodes"] / bfs_r["avg_explored_nodes"]
                    recs.append(
                        f"A* and BFS return equally optimal paths, but A* explored {reduction:.0%} "
                        "fewer nodes; prefer A* for large or complex mazes."
                    )
                else:
                    recs.append(
                        "BFS explored no more nodes than A* on this maze; BFS is a simple, "
                        "reliable choice for small or multi-path mazes where the shortest path is needed."
                    )
            else:
                recs.append(
                    "BFS and A* path lengths differ, which indicates a problem; BFS is the "
                    "reference for shortest paths."
                )

        if "dfs" in found:
            dfs_r = found["dfs"]
            if dfs_r["path_length"] > shortest_len:
                recs.append(
                    f"DFS path is {dfs_r['path_length'] - shortest_len} nodes longer than the shortest "
                    "path; use DFS only when any solution is acceptable or memory is tight, and prefer "
                    "BFS or A* when the shortest path is required."
                )
            else:
                recs.append(
                    "DFS found a shortest path on this maze, but this is not guaranteed in general; "
                    "use BFS or A* when optimality matters."
                )

        if "astar" in found and "bfs" not in found and "dfs" not in found:
            recs.append("A* returns an optimal path with heuristic guidance; suitable for complex mazes.")

        return recs
