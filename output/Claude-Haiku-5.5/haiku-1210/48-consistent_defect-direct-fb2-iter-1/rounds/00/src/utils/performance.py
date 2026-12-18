"""Performance comparison and complexity evaluation for maze solvers."""

import tracemalloc

import numpy as np

from algorithms.common import (
    bfs_distances,
    check_maze_matrix,
    normalize_name,
    open_neighbors,
    validate_endpoints,
)
from config import (
    COMPLEXITY_DIFFICULTY_LEVELS,
    DEFAULT_ITERATIONS,
    EXPERT_DIFFICULTY,
    SOLVER_DISPLAY_NAMES,
    SUPPORTED_SOLVERS,
)
from path_finder import PathFinder

SPACE_COMPLEXITY_NOTES = {
    "dfs": "O(V): explicit stack plus visited set and parent links",
    "bfs": "O(V): FIFO queue plus parent map; the frontier may hold a full wave",
    "astar": "O(V): open heap plus g-score map and closed set",
}
TIME_COMPLEXITY_NOTES = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V) with a consistent heuristic",
}


class PerformanceAnalyzer:
    """Compares solver performance and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    @staticmethod
    def _measure_peak_memory_kb(solve_callable):
        """Return peak traced memory in KB for one call, or None if tracing is already active."""
        if tracemalloc.is_tracing():
            solve_callable()
            return None
        tracemalloc.start()
        try:
            solve_callable()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        return peak / 1024.0

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Compare the given algorithms on one maze.

        Returns:
            dict with success, error, results (per-algorithm statistics),
            space_complexity, report (text) and recommendations (list[str]).
        """
        output = {
            "success": False,
            "error": None,
            "results": {},
            "space_complexity": {},
            "report": "",
            "recommendations": [],
        }
        try:
            maze = check_maze_matrix(maze_matrix)
            start, end = validate_endpoints(maze, start_point, end_point)
            if algorithms is None:
                algorithms = list(SUPPORTED_SOLVERS)
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            if not isinstance(algorithms, (list, tuple)) or not algorithms:
                raise ValueError("algorithms must be a non-empty list of algorithm names")
            names = []
            for algorithm in algorithms:
                name = normalize_name(algorithm, SUPPORTED_SOLVERS, "algorithm")
                if name not in names:
                    names.append(name)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            iterations = int(iterations)
        except (TypeError, ValueError) as exc:
            output["error"] = str(exc)
            return output

        stats = {}
        for name in names:
            times = []
            last = None
            for _ in range(iterations):
                last = self._finder.solve(name, maze, start, end)
                if last["error"]:
                    output["error"] = last["error"]
                    return output
                times.append(last["search_time"])
            peak_kb = self._measure_peak_memory_kb(
                lambda algo=name: self._finder.solve(algo, maze, start, end)
            )
            stats[name] = {
                "found_solution": last["found_solution"],
                "avg_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "peak_memory_kb": peak_kb,
                "time_complexity": TIME_COMPLEXITY_NOTES[name],
                "space_complexity": SPACE_COMPLEXITY_NOTES[name],
            }

        output["results"] = stats
        output["space_complexity"] = {n: SPACE_COMPLEXITY_NOTES[n] for n in names}
        output["report"] = self._build_report(maze, start, end, iterations, stats)
        output["recommendations"] = self._build_recommendations(stats)
        output["success"] = True
        return output

    @staticmethod
    def _build_report(maze, start, end, iterations, stats):
        lines = [
            "Algorithm performance comparison",
            f"Maze shape: {maze.shape[0]}x{maze.shape[1]}",
            f"Start: {list(start)}  End: {list(end)}  Iterations: {iterations}",
            "",
            f"{'Algorithm':<10}{'Avg time (ms)':>15}{'Min (ms)':>11}{'Max (ms)':>11}"
            f"{'Explored':>11}{'Path len':>10}{'Peak mem (KB)':>16}",
        ]
        for name, data in stats.items():
            peak = "n/a" if data["peak_memory_kb"] is None else f"{data['peak_memory_kb']:.1f}"
            lines.append(
                f"{SOLVER_DISPLAY_NAMES[name]:<10}"
                f"{data['avg_time'] * 1000:>15.4f}"
                f"{data['min_time'] * 1000:>11.4f}"
                f"{data['max_time'] * 1000:>11.4f}"
                f"{data['explored_nodes_count']:>11d}"
                f"{data['path_length']:>10d}"
                f"{peak:>16}"
            )
        lines.append("")
        lines.append("Space complexity:")
        for name, data in stats.items():
            lines.append(f"  {SOLVER_DISPLAY_NAMES[name]}: {data['space_complexity']}")
        lines.append("Time complexity:")
        for name, data in stats.items():
            lines.append(f"  {SOLVER_DISPLAY_NAMES[name]}: {data['time_complexity']}")
        return "\n".join(lines)

    @staticmethod
    def _build_recommendations(stats):
        recommendations = []
        found = {n: s for n, s in stats.items() if s["found_solution"]}
        if not found:
            return ["No algorithm found a path between the given start and end points; "
                    "check maze connectivity."]

        fastest = min(found, key=lambda n: found[n]["avg_time"])
        recommendations.append(
            f"Fastest on this maze: {SOLVER_DISPLAY_NAMES[fastest]} "
            f"(avg {found[fastest]['avg_time'] * 1000:.4f} ms)."
        )
        shortest = min(s["path_length"] for s in found.values())
        optimal = [SOLVER_DISPLAY_NAMES[n] for n, s in found.items() if s["path_length"] == shortest]
        recommendations.append(
            f"Shortest path length found: {shortest} cells (by {', '.join(optimal)})."
        )
        if "dfs" in found:
            if found["dfs"]["path_length"] > shortest:
                recommendations.append(
                    f"DFS returned a path of {found['dfs']['path_length']} cells, longer than the "
                    f"shortest ({shortest}); use BFS or A* when optimality matters."
                )
            else:
                recommendations.append(
                    "DFS suits single-path problems with relatively low memory use."
                )
        if "bfs" in found:
            recommendations.append(
                "BFS guarantees the shortest path and suits multi-path mazes."
            )
        if "bfs" in found and "astar" in found and stats["bfs"]["explored_nodes_count"] > 0:
            ratio = stats["astar"]["explored_nodes_count"] / stats["bfs"]["explored_nodes_count"]
            if ratio < 0.8:
                recommendations.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored while keeping an "
                    "optimal path; prefer A* for larger or complex mazes."
                )
            else:
                recommendations.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored on this maze; "
                    "for small, simple mazes BFS is sufficient and A* overhead is not justified."
                )
        if "astar" in found and "bfs" not in found:
            recommendations.append(
                "A* finds optimal paths efficiently; it is best for small, simple mazes or "
                "when a heuristic-guided search is needed."
            )
        return recommendations

    def evaluate_complexity(self, maze_matrix):
        """Evaluate a maze's complexity.

        The start is the first open cell (row-major) and the end is the cell farthest
        from it. The complexity score is 100 * path_length / open_cells; branch points
        and dead ends are reported in the statistics but do not contribute to the score.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics
            (path_length, branch_points, dead_ends, open_cells).
        """
        output = {
            "success": False,
            "error": None,
            "complexity_score": None,
            "difficulty": None,
            "statistics": {},
        }
        try:
            maze = check_maze_matrix(maze_matrix)
            open_points = np.argwhere(maze == 0)
            if open_points.size == 0:
                raise ValueError("maze has no passable cells to evaluate")
            start = (int(open_points[0][0]), int(open_points[0][1]))
            distances = bfs_distances(maze, start)
            end, max_dist = start, -1
            for point, dist in distances.items():
                if dist > max_dist:
                    end, max_dist = point, dist
            path_length = max_dist + 1

            open_cells = len(open_points)
            branch_points = 0
            dead_ends = 0
            for row, col in open_points:
                degree = sum(1 for _ in open_neighbors(maze, (int(row), int(col))))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            score = round(100.0 * path_length / open_cells, 2)
            difficulty = EXPERT_DIFFICULTY
            for threshold, level in COMPLEXITY_DIFFICULTY_LEVELS:
                if path_length <= threshold:
                    difficulty = level
                    break
            output.update(
                success=True,
                complexity_score=score,
                difficulty=difficulty,
                statistics={
                    "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
                    "start_point": [start[0], start[1]],
                    "end_point": [end[0], end[1]],
                    "path_length": path_length,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_cells": open_cells,
                },
            )
        except (TypeError, ValueError) as exc:
            output["error"] = str(exc)
        return output
