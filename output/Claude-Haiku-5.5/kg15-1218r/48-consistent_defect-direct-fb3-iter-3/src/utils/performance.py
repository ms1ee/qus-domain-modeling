"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import operator
import statistics
import tracemalloc

import numpy as np

import config
from algorithms.common import open_mask, open_neighbors
from maze_validator import MazeValidator
from path_finder import PathFinder

ALGORITHM_ALIASES = {"dfs": "dfs", "bfs": "bfs", "astar": "astar", "a*": "astar", "a_star": "astar"}

COMPLEXITY_NOTES = {
    "dfs": {
        "time": "O(V + E)",
        "space": "O(V): visited matrix plus explicit route stack",
        "strength": "low memory; good for single-path mazes",
    },
    "bfs": {
        "time": "O(V + E)",
        "space": "O(V): queue and parent map",
        "strength": "guarantees the shortest path; suited to multi-path mazes",
    },
    "astar": {
        "time": "O(E log V) with a consistent heuristic",
        "space": "O(V): open heap plus g-score and parent maps",
        "strength": "optimal path with fewer expansions; suited to larger or complex mazes",
    },
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self, path_finder=None, validator=None):
        self.path_finder = path_finder or PathFinder()
        self.validator = validator or MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run the requested algorithms repeatedly and build a comparison report.

        Args:
            maze_matrix: maze as a 2-D numpy array (0 path, 1 wall).
            start_point, end_point: [row, col] coordinates.
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with success, error, results (per algorithm statistics),
            time_comparison, explored_comparison, path_length_comparison,
            space_comparison, report (text) and recommendations (list[str]).
        """
        output = {
            "success": False,
            "error": None,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "space_comparison": {},
            "report": "",
            "recommendations": [],
        }

        names, error = self._normalize_algorithms(algorithms)
        if error:
            output["error"] = error
            return output
        try:
            runs = operator.index(iterations)
        except TypeError:
            output["error"] = f"iterations must be an integer, got {iterations!r}"
            return output
        if runs < 1:
            output["error"] = "iterations must be at least 1"
            return output

        validation = self.validator.validate(maze_matrix, start_point, end_point)
        # Unreachable end points are allowed: the algorithms then report found_solution False.
        if not validation["valid"] and validation["reachable"] is not False:
            output["error"] = validation["error_message"]
            return output

        maze = np.asarray(maze_matrix)
        for name in names:
            times = []
            first = None
            for _ in range(runs):
                outcome = self.path_finder.solve(name, maze, start_point, end_point)
                if outcome["error"]:
                    output["error"] = outcome["error"]
                    return output
                times.append(float(outcome["search_time"]))
                if first is None:
                    first = outcome
            output["results"][name] = {
                "found_solution": first["found_solution"],
                "path_length": first["path_length"],
                "explored_nodes_count": first["explored_nodes_count"],
                "avg_time": statistics.mean(times),
                "min_time": min(times),
                "max_time": max(times),
                "std_time": statistics.pstdev(times),
                "peak_memory_bytes": self._peak_memory(name, maze, start_point, end_point),
                "time_complexity": COMPLEXITY_NOTES[name]["time"],
                "space_complexity": COMPLEXITY_NOTES[name]["space"],
            }

        results = output["results"]
        for name in names:
            output["time_comparison"][name] = results[name]["avg_time"]
            output["explored_comparison"][name] = results[name]["explored_nodes_count"]
            output["path_length_comparison"][name] = results[name]["path_length"]
            output["space_comparison"][name] = results[name]["peak_memory_bytes"]

        output["recommendations"] = self._recommendations(results, config.ASTAR_ADVANTAGE_RATIO)
        output["report"] = self._format_report(maze, start_point, end_point, runs, results,
                                               output["recommendations"])
        output["success"] = True
        return output

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        The solution route is the BFS shortest path between the first and last
        path cells (row-major order). The complexity score is
        100 * path_length / open_cells, so branch points and dead ends are not
        part of the route length; they are reported as details only.

        Returns:
            dict with success, error, complexity_score, difficulty and details
            (path_length, branch_points, dead_ends, open_cells, start_point,
            end_point, reachable, maze_shape).
        """
        output = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "details": {},
        }
        validation = self.validator.validate(maze_matrix)
        if not validation["valid"]:
            output["error"] = validation["error_message"]
            return output

        maze = np.asarray(maze_matrix)
        grid = open_mask(maze)
        rows, cols = maze.shape
        open_cells = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c]]
        if not open_cells:
            output["error"] = "Maze has no path cells (value 0)"
            return output

        start = open_cells[0]
        end = open_cells[-1]
        solution = self.path_finder.solve("bfs", maze, list(start), list(end))
        reachable = bool(solution["found_solution"])
        path_length = int(solution["path_length"]) if reachable else 0

        branch_points = 0
        dead_ends = 0
        for node in open_cells:
            degree = sum(1 for _ in open_neighbors(grid, node))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        total_open = len(open_cells)
        score = round(100.0 * path_length / total_open, 2)
        if not reachable:
            difficulty = "Unsolvable"
        else:
            difficulty = config.COMPLEXITY_DEFAULT_DIFFICULTY
            for threshold, label in config.COMPLEXITY_DIFFICULTY_THRESHOLDS:
                if score >= threshold:
                    difficulty = label
                    break

        output.update({
            "success": True,
            "complexity_score": score,
            "difficulty": difficulty,
            "details": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": total_open,
                "start_point": list(start),
                "end_point": list(end),
                "reachable": reachable,
                "maze_shape": [rows, cols],
            },
        })
        return output

    @staticmethod
    def _normalize_algorithms(algorithms):
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return None, "algorithms must be a non-empty list such as ['dfs', 'bfs', 'astar']"
        names = []
        for item in algorithms:
            key = ALGORITHM_ALIASES.get(str(item).strip().lower())
            if key is None:
                return None, f"Unsupported algorithm {item!r}; choose 'dfs', 'bfs' or 'astar'"
            if key not in names:
                names.append(key)
        return names, None

    def _peak_memory(self, name, maze, start_point, end_point):
        started = not tracemalloc.is_tracing()
        if started:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            baseline = tracemalloc.get_traced_memory()[0]
            self.path_finder.solve(name, maze, start_point, end_point)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            if started:
                tracemalloc.stop()
        return int(max(0, peak - baseline))

    @staticmethod
    def _recommendations(results, advantage_ratio):
        found = {name: r for name, r in results.items() if r["found_solution"]}
        if not found:
            return [
                "No algorithm found a path between the start and end points; "
                "check that the end point is reachable from the start point."
            ]

        recs = []
        fastest = min(found, key=lambda n: found[n]["avg_time"])
        recs.append(
            f"Fastest on this maze: {fastest.upper()} "
            f"(average {found[fastest]['avg_time'] * 1000:.3f} ms)."
        )

        shortest = min(r["path_length"] for r in found.values())
        optimal = [n for n in found if found[n]["path_length"] == shortest]
        for name in found:
            extra = found[name]["path_length"] - shortest
            if extra > 0:
                recs.append(
                    f"{name.upper()} returned a path {extra} steps longer than the shortest "
                    f"({shortest} steps); use it for single-path mazes where optimality is not "
                    "required, and prefer BFS or A* when the shortest route matters."
                )

        if "bfs" in found and "astar" in found:
            bfs_nodes = found["bfs"]["explored_nodes_count"]
            astar_nodes = found["astar"]["explored_nodes_count"]
            ratio = astar_nodes / bfs_nodes if bfs_nodes else 1.0
            if ratio <= advantage_ratio:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored while matching the "
                    f"optimal length ({shortest} steps); prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored on this maze; the "
                    "advantage is small here, so BFS is a simple choice for multi-path mazes."
                )

        if "bfs" in optimal:
            recs.append(
                "BFS guarantees the shortest path, making it suitable for multi-path mazes."
            )

        if "dfs" in found and len(found) > 1:
            lowest_mem = min(found, key=lambda n: found[n]["peak_memory_bytes"])
            if lowest_mem == "dfs":
                recs.append(
                    "DFS used the least peak memory; it suits memory-constrained single-path "
                    "searches."
                )
        return recs

    @staticmethod
    def _format_report(maze, start_point, end_point, runs, results, recommendations):
        rows, cols = maze.shape
        lines = [
            "Algorithm performance comparison",
            f"Maze shape: {rows}x{cols}",
            f"Start: {list(start_point)}  End: {list(end_point)}",
            f"Iterations per algorithm: {runs}",
            "",
            "Time performance (seconds):",
        ]
        for name, r in results.items():
            lines.append(
                f"  {name.upper():<6} avg={r['avg_time']:.6f}  min={r['min_time']:.6f}  "
                f"max={r['max_time']:.6f}  std={r['std_time']:.6f}"
            )
        lines.append("")
        lines.append("Explored nodes:")
        for name, r in results.items():
            lines.append(f"  {name.upper():<6} {r['explored_nodes_count']}")
        lines.append("")
        lines.append("Path length (steps):")
        for name, r in results.items():
            status = "found" if r["found_solution"] else "not found"
            lines.append(f"  {name.upper():<6} {r['path_length']} ({status})")
        lines.append("")
        lines.append("Space usage (peak traced bytes) and complexity:")
        for name, r in results.items():
            lines.append(
                f"  {name.upper():<6} {r['peak_memory_bytes']} bytes; time {r['time_complexity']}; "
                f"space {r['space_complexity']}"
            )
        lines.append("")
        lines.append("Recommendations:")
        for rec in recommendations:
            lines.append(f"  - {rec}")
        return "\n".join(lines)
