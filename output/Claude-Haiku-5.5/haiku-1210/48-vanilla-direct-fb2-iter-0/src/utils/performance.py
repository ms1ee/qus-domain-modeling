"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import statistics
import tracemalloc

from algorithms.common import (
    bfs_distances,
    check_maze_array,
    check_point_on_maze,
    find_farthest_node,
    open_neighbors,
    to_open_grid,
)
from config import (
    COMPLEXITY_WEIGHTS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    VERY_HARD_LABEL,
)
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V): stack plus visited/parent maps; low memory for single-path search",
    "bfs": "O(V): queue plus visited/parent maps; frontier can grow wide",
    "astar": "O(V): open heap plus g-score/parent maps",
}
TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V)",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self, finder=None):
        self._finder = finder if finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms, iterations=DEFAULT_ITERATIONS):
        """Benchmark algorithms on one maze.

        Args:
            maze_matrix: maze ndarray (0 path, 1 wall).
            start_point, end_point: [row, col] coordinates.
            algorithms: list of names from "dfs", "bfs", "astar".
            iterations: number of timed repetitions per algorithm (>= 1).

        Returns:
            dict with success, error, maze_shape, iterations, algorithms,
            results (per-algorithm statistics including avg/min/max/std time,
            explored nodes, path length and peak memory), time_comparison,
            explored_comparison, path_length_comparison, space_complexity and
            recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "maze_shape": None,
            "iterations": iterations,
            "algorithms": [],
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }
        try:
            maze = check_maze_array(maze_matrix)
            start = check_point_on_maze(maze, start_point, "start point")
            end = check_point_on_maze(maze, end_point, "end point")
            names = self._normalize_algorithms(algorithms)
            runs = self._validate_iterations(iterations)
        except ValueError as exc:
            report["error"] = str(exc)
            return report

        report["maze_shape"] = [int(maze.shape[0]), int(maze.shape[1])]
        report["algorithms"] = names
        try:
            for name in names:
                stats = self._measure(name, maze, start, end, runs)
                report["results"][name] = stats
                report["time_comparison"][name] = stats["avg_search_time"]
                report["explored_comparison"][name] = stats["explored_nodes_count"]
                report["path_length_comparison"][name] = stats["path_length"]
                report["space_complexity"][name] = {
                    "time": TIME_COMPLEXITY[name],
                    "space": SPACE_COMPLEXITY[name],
                    "peak_memory_bytes": stats["peak_memory_bytes"],
                }
        except ValueError as exc:
            report["error"] = str(exc)
            return report

        report["recommendations"] = self._build_recommendations(report["results"])
        report["success"] = True
        return report

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        Start defaults to the first open cell in row-major order; end defaults
        to the reachable cell farthest from start. The score is a weighted sum
        of path length, branch points, dead ends and open cells, so larger
        and more intricate mazes score higher.

        Returns a dict with success, error, complexity_score, difficulty_level,
        path_length, branch_points, dead_ends, open_cells, maze_shape,
        start_point, end_point and statistics.
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "maze_shape": None,
            "start_point": None,
            "end_point": None,
            "statistics": {},
        }
        try:
            maze = check_maze_array(maze_matrix)
            open_grid = to_open_grid(maze)
            open_nodes = [(r, c) for r, row in enumerate(open_grid)
                          for c, is_open in enumerate(row) if is_open]
            if not open_nodes:
                raise ValueError("maze contains no open path cells")

            if start_point is not None:
                start = check_point_on_maze(maze, start_point, "start point")
            else:
                start = open_nodes[0]
            dist = bfs_distances(open_grid, start)

            if end_point is not None:
                end = check_point_on_maze(maze, end_point, "end point")
                if end not in dist:
                    raise ValueError("end point is not reachable from start point")
            else:
                end = find_farthest_node(open_grid, start)

            branch_points = 0
            dead_ends = 0
            for node in open_nodes:
                degree = sum(1 for _ in open_neighbors(open_grid, node))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            path_length = dist[end]
            open_count = len(open_nodes)
            w = COMPLEXITY_WEIGHTS
            score = round(
                w["path_length"] * path_length
                + w["branch_points"] * branch_points
                + w["dead_ends"] * dead_ends
                + w["open_cells"] * open_count,
                2,
            )
            level = VERY_HARD_LABEL
            for limit, label in DIFFICULTY_THRESHOLDS:
                if score < limit:
                    level = label
                    break

            report.update(
                {
                    "success": True,
                    "complexity_score": score,
                    "difficulty_level": level,
                    "path_length": path_length,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_cells": open_count,
                    "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
                    "start_point": list(start),
                    "end_point": list(end),
                    "statistics": {
                        "path_length": path_length,
                        "branch_points": branch_points,
                        "dead_ends": dead_ends,
                        "open_cells": open_count,
                    },
                }
            )
        except ValueError as exc:
            report["error"] = str(exc)
        return report

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of names: dfs, bfs, astar")
        names = []
        for algo in algorithms:
            key = algo.lower() if isinstance(algo, str) else None
            if key not in PathFinder.ALGORITHMS:
                raise ValueError(
                    f"unsupported algorithm {algo!r}; choose from dfs, bfs, astar"
                )
            if key not in names:
                names.append(key)
        return names

    @staticmethod
    def _validate_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
            raise ValueError("iterations must be a positive integer")
        return iterations

    def _measure(self, name, maze, start, end, runs):
        times = []
        last = None
        for _ in range(runs):
            last = self._finder.solve(name, maze, start, end)
            if last["error"]:
                raise ValueError(last["error"])
            times.append(last["search_time"])

        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self._finder.solve(name, maze, start, end)
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()

        return {
            "algorithm": name,
            "found_solution": last["found_solution"],
            "path_length": last["path_length"],
            "explored_nodes_count": last["explored_nodes_count"],
            "avg_search_time": statistics.mean(times),
            "min_search_time": min(times),
            "max_search_time": max(times),
            "std_search_time": statistics.pstdev(times) if len(times) > 1 else 0.0,
            "peak_memory_bytes": int(peak),
            "iterations": runs,
        }

    @staticmethod
    def _build_recommendations(results):
        recs = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return ["No algorithm found a path between the start and end points; "
                    "check the maze connectivity."]

        missing = [n for n in results if n not in found]
        if missing:
            recs.append(f"No path found by {', '.join(m.upper() for m in missing)}; "
                        "their timings are not directly comparable.")

        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        recs.append(f"Fastest on this maze: {fastest.upper()} "
                    f"(average {found[fastest]['avg_search_time']:.6f} s).")

        shortest = min(r["path_length"] for r in found.values())
        optimal = sorted(n for n, r in found.items() if r["path_length"] == shortest)
        recs.append(f"Shortest path length found: {shortest} steps "
                    f"(achieved by {', '.join(o.upper() for o in optimal)}).")

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            extra = (found["dfs"]["path_length"] - shortest) / max(shortest, 1) * 100
            recs.append(f"DFS path is {extra:.0f}% longer than the shortest path; use BFS or A* "
                        "when the shortest path is required.")

        if "bfs" in found:
            recs.append("BFS guarantees the shortest path and suits multi-path mazes.")

        if "bfs" in found and "astar" in found:
            b_explored = found["bfs"]["explored_nodes_count"]
            a_explored = found["astar"]["explored_nodes_count"]
            if b_explored > 0:
                ratio = a_explored / b_explored
                if ratio <= 0.8:
                    recs.append(
                        f"A* explored {ratio:.0%} of the nodes explored by BFS while returning "
                        "an optimal path of the same length; prefer A* for large or complex mazes."
                    )
                else:
                    recs.append(
                        f"A* explored {ratio:.0%} of BFS's nodes on this maze; the heuristic gain "
                        "is small here, so BFS is adequate for small mazes."
                    )
        elif "astar" in found:
            recs.append("A* returns an optimal path using a heuristic; suitable for complex mazes.")

        low_mem = min(found, key=lambda n: found[n]["peak_memory_bytes"])
        recs.append(f"Lowest peak memory: {low_mem.upper()} "
                    f"({found[low_mem]['peak_memory_bytes']} bytes).")
        if low_mem == "dfs":
            recs.append("DFS has the lowest memory footprint; suitable for single-path search "
                        "when optimality is not required.")
        return recs
