"""Algorithm performance comparison and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from algorithms.common import iter_neighbors
from config import (
    COMPLEXITY_WEIGHTS,
    DEFAULT_ALGORITHMS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    EXPERT_LABEL,
    SUPPORTED_SOLVERS,
)
from maze_validator import MazeValidator, normalize_point
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    TIME_COMPLEXITY = {
        "dfs": "O(V + E)",
        "bfs": "O(V + E)",
        "astar": "O(E log V)",
    }
    SPACE_COMPLEXITY = {
        "dfs": "O(V): stack and visited set; usually the lowest memory use",
        "bfs": "O(V): queue, parent and discovered sets; can hold a wide frontier",
        "astar": "O(V): open heap plus g-cost, parent and closed sets",
    }

    def __init__(self):
        self.path_finder = PathFinder()
        self.validator = MazeValidator()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=DEFAULT_ALGORITHMS,
        iterations=DEFAULT_ITERATIONS,
    ):
        """Run each algorithm repeatedly and build a comparison report.

        Args:
            maze_matrix: 2D numpy array (0 = path, 1 = wall).
            start_point: [row, col] start coordinates.
            end_point: [row, col] end coordinates.
            algorithms: Iterable of "dfs", "bfs", "astar".
            iterations: Number of timed runs per algorithm (>= 1).

        Returns:
            dict: ``success``, ``error``, ``iterations``, ``time_performance``
            (mean/min/max/stdev seconds per algorithm), ``explored_nodes``,
            ``path_length``, ``found_solution``, ``peak_memory_bytes``,
            ``space_complexity``, ``time_complexity``, ``recommendations``
            (list[str]) and ``report`` (text).
        """
        try:
            algs = self._normalize_algorithms(algorithms)
        except ValueError as exc:
            return self._error(str(exc))
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return self._error("iterations must be an integer >= 1")
        iterations = int(iterations)

        errors = self.validator.check_format(maze_matrix)
        if not errors:
            errors += self.validator.check_point(maze_matrix, start_point, "start_point")
            errors += self.validator.check_point(maze_matrix, end_point, "end_point")
        if errors:
            return self._error("; ".join(errors))
        start = normalize_point(start_point, "start_point")
        end = normalize_point(end_point, "end_point")

        time_stats, explored, path_len, found, memory = {}, {}, {}, {}, {}
        for alg in algs:
            times = []
            last = None
            for _ in range(iterations):
                res = self.path_finder.solve(alg, maze_matrix, list(start), list(end))
                if not res["success"]:
                    return self._error(res["error"])
                times.append(res["search_time"])
                last = res
            time_stats[alg] = {
                "mean": statistics.fmean(times),
                "min": min(times),
                "max": max(times),
                "stdev": statistics.stdev(times) if len(times) > 1 else 0.0,
                "runs": iterations,
            }
            explored[alg] = last["explored_nodes_count"]
            path_len[alg] = last["path_length"]
            found[alg] = last["found_solution"]
            memory[alg] = self._peak_memory(alg, maze_matrix, start, end)

        recommendations = self._recommendations(algs, time_stats, explored, path_len, found, memory)
        report = self._format_report(algs, time_stats, explored, path_len, found, memory, recommendations)
        return {
            "success": True,
            "error": None,
            "iterations": iterations,
            "time_performance": time_stats,
            "explored_nodes": explored,
            "path_length": path_len,
            "found_solution": found,
            "peak_memory_bytes": memory,
            "space_complexity": {a: self.SPACE_COMPLEXITY[a] for a in algs},
            "time_complexity": {a: self.TIME_COMPLEXITY[a] for a in algs},
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        The solution path runs from the first to the last path cell (row-major
        order). Branch points (>= 3 open neighbours) and dead ends (exactly 1)
        are reported as statistics; the path length counts only the solution
        path. The score combines the path fraction (path cells / open cells)
        and the junction density ((branch points + dead ends) / open cells),
        so it reflects both size and structure.

        Returns:
            dict: ``success``, ``error``, ``complexity_score`` (0-100),
            ``difficulty_level``, ``statistics`` (path_length, branch_points,
            dead_ends, open_cells, path_reachable, maze_shape, start_point,
            end_point).
        """
        errors = self.validator.check_format(maze_matrix)
        if errors:
            return {"success": False, "error": "; ".join(errors),
                    "complexity_score": None, "difficulty_level": None, "statistics": None}
        open_cells = np.argwhere(maze_matrix == 0)
        if len(open_cells) == 0:
            return {"success": False, "error": "maze contains no path cells",
                    "complexity_score": None, "difficulty_level": None, "statistics": None}

        start = [int(open_cells[0][0]), int(open_cells[0][1])]
        end = [int(open_cells[-1][0]), int(open_cells[-1][1])]
        res = self.path_finder.solve("bfs", maze_matrix, start, end)
        reachable = bool(res["success"] and res["found_solution"])
        path_length = res["path_length"] if reachable else 0

        branch_points = 0
        dead_ends = 0
        shape = maze_matrix.shape
        for r, c in open_cells:
            node = (int(r), int(c))
            degree = sum(1 for nb in iter_neighbors(node, shape) if maze_matrix[nb[0], nb[1]] == 0)
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        total_open = len(open_cells)
        path_fraction = path_length / total_open
        junction_density = (branch_points + dead_ends) / total_open
        score = 100.0 * (
            COMPLEXITY_WEIGHTS["path_fraction"] * path_fraction
            + COMPLEXITY_WEIGHTS["junction_density"] * junction_density
        )
        score = round(min(100.0, max(0.0, score)), 2)

        difficulty = EXPERT_LABEL
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score < threshold:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": total_open,
                "path_reachable": reachable,
                "maze_shape": list(shape),
                "start_point": start,
                "end_point": end,
            },
        }

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        algs = []
        for alg in list(algorithms):
            if not isinstance(alg, str) or alg.lower() not in SUPPORTED_SOLVERS:
                raise ValueError(f"unsupported algorithm {alg!r}; choose from {list(SUPPORTED_SOLVERS)}")
            if alg.lower() not in algs:
                algs.append(alg.lower())
        if not algs:
            raise ValueError("at least one algorithm must be specified")
        return algs

    def _peak_memory(self, alg, maze_matrix, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        self.path_finder.solve(alg, maze_matrix, list(start), list(end))
        _, peak = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _recommendations(algs, time_stats, explored, path_len, found, memory):
        recs = []
        found_algs = [a for a in algs if found[a]]
        if not found_algs:
            recs.append(
                "No algorithm found a path between the start and end points; verify "
                "connectivity with MazeValidator before choosing an algorithm."
            )
            return recs

        shortest = min(path_len[a] for a in found_algs)
        optimal = [a for a in found_algs if path_len[a] == shortest]
        recs.append(
            f"Shortest path on this maze has {shortest} cells; algorithms that found it: "
            f"{', '.join(optimal)}."
        )
        if "dfs" in found_algs and path_len["dfs"] > shortest:
            recs.append(
                f"DFS returned a path of {path_len['dfs']} cells, "
                f"{path_len['dfs'] - shortest} longer than the shortest path; use BFS or A* "
                "when the shortest path is required (BFS is suitable for multi-path mazes)."
            )
        if "bfs" in found_algs and "astar" in found_algs:
            bfs_explored = explored["bfs"]
            ratio = explored["astar"] / bfs_explored if bfs_explored else 1.0
            if ratio < 0.8:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes explored by BFS while returning a "
                    "path of the same length; prefer A* for larger or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes explored by BFS on this maze; the "
                    "heuristic gives little benefit here, so BFS is a fine choice for small, "
                    "simple mazes."
                )
        fastest = min(found_algs, key=lambda a: time_stats[a]["mean"])
        recs.append(
            f"Fastest mean search time: {fastest} ({time_stats[fastest]['mean']:.6f} s)."
        )
        if memory:
            lowest = min(algs, key=lambda a: memory[a])
            recs.append(
                f"Lowest peak memory: {lowest} ({memory[lowest]} bytes); DFS generally needs "
                "the least memory for single-path searches."
            )
        return recs

    @staticmethod
    def _format_report(algs, time_stats, explored, path_len, found, memory, recs):
        lines = ["Algorithm performance comparison", "=" * 60]
        lines.append(f"{'algorithm':<10}{'mean(s)':>12}{'explored':>12}{'path_len':>12}{'found':>8}{'peak(B)':>12}")
        for alg in algs:
            lines.append(
                f"{alg:<10}{time_stats[alg]['mean']:>12.6f}{explored[alg]:>12}"
                f"{path_len[alg]:>12}{str(found[alg]):>8}{memory.get(alg, 0):>12}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recs)
        return "\n".join(lines)

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "time_performance": {},
            "explored_nodes": {},
            "path_length": {},
            "found_solution": {},
            "peak_memory_bytes": {},
            "space_complexity": {},
            "time_complexity": {},
            "recommendations": [],
            "report": "",
        }
