"""Algorithm benchmarking and maze complexity evaluation."""
import tracemalloc
from statistics import mean
from time import perf_counter

import numpy as np

from algorithms.astar_solver import solve_astar
from algorithms.bfs_solver import solve_bfs
from algorithms.common import (
    bfs_distances,
    check_maze_matrix,
    count_open_neighbors,
    farthest_cell,
    normalize_point,
    prepare_solver_inputs,
)
from algorithms.dfs_solver import solve_dfs
from config import (
    BRANCH_WEIGHT,
    DEAD_END_WEIGHT,
    DIFFICULTY_THRESHOLDS,
    DIFFICULTY_TOP_LABEL,
)

SOLVERS = {"dfs": solve_dfs, "bfs": solve_bfs, "astar": solve_astar}
ALGORITHM_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}
SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case: explicit stack plus parent map; low memory for single paths",
    "bfs": "O(V) worst case: queue plus parent map; grows with the search frontier",
    "astar": "O(V) worst case: open heap plus g-score and closed sets",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Benchmark the requested algorithms on one maze.

        Args:
            maze_matrix: numpy.ndarray maze (0 path, 1 wall).
            start_point, end_point: [row, col] coordinates.
            algorithms: list of names from {"dfs", "bfs", "astar"}.
            iterations: positive number of timed repetitions per algorithm.

        Returns:
            dict with success, error, results (per algorithm), recommendations
            (list[str]) and report (formatted text).
        """
        failure = {"success": False, "results": {}, "recommendations": [], "report": ""}
        try:
            maze, start, end = prepare_solver_inputs(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return {**failure, "error": str(exc)}

        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return {**failure, "error": "algorithms must be a non-empty list of names"}
        names = []
        for algorithm in algorithms:
            key = str(algorithm).lower()
            if key not in SOLVERS:
                return {**failure, "error": f"unsupported algorithm '{algorithm}'; "
                        f"supported: {', '.join(SOLVERS)}"}
            if key not in names:
                names.append(key)

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return {**failure, "error": "iterations must be a positive integer"}

        results = {name: self._benchmark(name, maze, start, end, int(iterations))
                   for name in names}
        errors = {n: r["error"] for n, r in results.items() if r["error"]}
        if len(errors) == len(results):
            return {**failure, "error": "all algorithms failed: " + "; ".join(errors.values())}

        recommendations = self._recommend(results)
        report = self._format_report(results, recommendations, maze.shape, start, end)
        return {
            "success": True,
            "error": None,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "results": results,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        If start/end are omitted, the first open cell (row-major) is used as start
        and the farthest reachable open cell as end.

        Returns:
            dict with success, complexity_score, difficulty and statistics
            (path_length, branch_points, dead_ends, open_cells, maze_shape).
        """
        try:
            check_maze_matrix(maze_matrix)
            maze = maze_matrix
            open_mask = maze == 0
            if not open_mask.any():
                raise ValueError("maze has no open path cells")

            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = normalize_point(start_point, "start_point")
                self._check_open(maze, start, "start_point")

            dist = bfs_distances(maze, start)
            if end_point is None:
                end = farthest_cell(maze, start)
            else:
                end = normalize_point(end_point, "end_point")
                self._check_open(maze, end, "end_point")
                if end not in dist:
                    raise ValueError("end point is not reachable from start point")
            path_length = dist[end]

            branch_points = 0
            dead_ends = 0
            for row, col in np.argwhere(open_mask):
                neighbors = count_open_neighbors(maze, int(row), int(col))
                if neighbors >= 3:
                    branch_points += 1
                elif neighbors == 1:
                    dead_ends += 1
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "complexity_score": 0.0,
                    "difficulty": None, "statistics": {}}

        score = round(path_length + BRANCH_WEIGHT * branch_points
                      + DEAD_END_WEIGHT * dead_ends, 2)
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": self._difficulty(score),
            "statistics": {
                "path_length": int(path_length),
                "branch_points": int(branch_points),
                "dead_ends": int(dead_ends),
                "open_cells": int(open_mask.sum()),
                "maze_shape": (int(maze.shape[0]), int(maze.shape[1])),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
            },
        }

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _check_open(maze, point, name):
        rows, cols = maze.shape
        if not (0 <= point[0] < rows and 0 <= point[1] < cols):
            raise ValueError(f"{name} {list(point)} is out of bounds")
        if int(maze[point[0], point[1]]) != 0:
            raise ValueError(f"{name} {list(point)} is a wall")

    @staticmethod
    def _difficulty(score):
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return DIFFICULTY_TOP_LABEL

    @staticmethod
    def _benchmark(name, maze, start, end, iterations):
        solver = SOLVERS[name]
        times = []
        explored = []
        last = None
        for _ in range(iterations):
            began = perf_counter()
            last = solver(maze, list(start), list(end))
            times.append(perf_counter() - began)
            explored.append(last["explored_nodes_count"])

        # Separate run for memory measurement to avoid tracing overhead in timings.
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        solver(maze, list(start), list(end))
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()

        return {
            "name": ALGORITHM_NAMES[name],
            "found_solution": bool(last["found_solution"]),
            "mean_search_time": mean(times),
            "min_search_time": min(times),
            "max_search_time": max(times),
            "explored_nodes_count": int(round(mean(explored))),
            "path_length": int(last["path_length"]),
            "peak_memory_bytes": int(max(0, peak - base)),
            "space_complexity": SPACE_COMPLEXITY[name],
            "error": last["error"],
        }

    @staticmethod
    def _recommend(results):
        recs = []
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            recs.append("No algorithm found a path; verify that start and end points are connected.")
            return recs

        fastest = min(found, key=lambda n: found[n]["mean_search_time"])
        recs.append(
            f"Fastest on this maze: {ALGORITHM_NAMES[fastest]} "
            f"({found[fastest]['mean_search_time'] * 1000:.3f} ms mean search time)."
        )
        lowest_mem = min(found, key=lambda n: found[n]["peak_memory_bytes"])
        recs.append(
            f"Lowest peak memory: {ALGORITHM_NAMES[lowest_mem]} "
            f"({found[lowest_mem]['peak_memory_bytes']} bytes); prefer it for memory-constrained single-path search."
        )

        shortest = min(r["path_length"] for r in found.values())
        optimal = [ALGORITHM_NAMES[n] for n in found if found[n]["path_length"] == shortest]
        recs.append(f"Shortest path length found: {shortest} steps (by {', '.join(optimal)}).")

        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            extra = found["dfs"]["path_length"] - shortest
            pct = 100.0 * extra / max(shortest, 1)
            recs.append(
                f"DFS path is {extra} steps ({pct:.1f}%) longer than the shortest path; "
                "use DFS when any valid path is sufficient."
            )
        if "bfs" in found:
            recs.append(
                "BFS guarantees the shortest path; suitable for finding shortest paths in multi-path mazes."
            )
        if "astar" in found:
            recs.append(
                "A* guarantees an optimal path with heuristic guidance; suitable for complex or large mazes."
            )
        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["explored_nodes_count"]
            astar_explored = found["astar"]["explored_nodes_count"]
            if bfs_explored > 0:
                ratio = astar_explored / bfs_explored
                if ratio <= 0.8:
                    recs.append(
                        f"A* explored {ratio * 100:.1f}% of the nodes BFS explored while keeping an optimal path; "
                        "prefer A* for large or complex mazes."
                    )
                else:
                    recs.append(
                        f"A* explored {ratio * 100:.1f}% of BFS nodes on this maze; savings are small, "
                        "so BFS is equally suitable for small or open mazes."
                    )
        return recs

    @staticmethod
    def _format_report(results, recommendations, shape, start, end):
        lines = [
            "Algorithm comparison report",
            f"Maze shape: {shape[0]}x{shape[1]}",
            f"Start: {list(start)}  End: {list(end)}",
            "",
            f"{'Algorithm':<10}{'Found':<7}{'Mean ms':<12}{'Explored':<11}"
            f"{'Path len':<10}{'Peak KB':<10}",
        ]
        for name, res in results.items():
            lines.append(
                f"{res['name']:<10}{str(res['found_solution']):<7}"
                f"{res['mean_search_time'] * 1000:<12.3f}{res['explored_nodes_count']:<11}"
                f"{res['path_length']:<10}{res['peak_memory_bytes'] / 1024:<10.2f}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {item}" for item in recommendations)
        return "\n".join(lines)
