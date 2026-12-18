"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import (ensure_maze_matrix, normalize_algorithm_name,
                               open_neighbors, prepare_search, to_open_map,
                               coordinate_from_input, check_in_bounds)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares DFS, BFS and A* on a maze and produces recommendations."""

    SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
    THEORETICAL_COMPLEXITY = {
        "dfs": {"time": "O(V + E)", "space": "O(V) explicit stack"},
        "bfs": {"time": "O(V + E)", "space": "O(V) queue and parent map"},
        "astar": {"time": "O(E log V) with consistent heuristic", "space": "O(V) open and closed sets"},
    }

    def __init__(self, iterations=5):
        self.iterations = iterations
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=None):
        """Run the selected algorithms and build a comparison report.

        Returns:
            dict with keys: success, error, algorithms, iterations,
            time_statistics, explored_nodes_comparison, path_length_comparison,
            found_solution, space_usage_bytes, space_complexity,
            recommendations (list[str]), report (str).
        """
        try:
            iters = self.iterations if iterations is None else iterations
            if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
                raise ValueError("iterations must be a positive integer")
            iters = int(iters)

            if algorithms is None:
                names = list(self.SUPPORTED_ALGORITHMS)
            elif isinstance(algorithms, str):
                names = [algorithms]
            else:
                names = list(algorithms)
            if not names:
                raise ValueError("algorithms must not be empty")
            normalized = []
            for alg in names:
                name = normalize_algorithm_name(alg, self.SUPPORTED_ALGORITHMS)
                if name not in normalized:
                    normalized.append(name)

            prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        time_stats, explored, lengths, found, space = {}, {}, {}, {}, {}
        for name in normalized:
            times = []
            last = None
            for _ in range(iters):
                last = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if not last["success"]:
                    return self._failure(last["error"])
                times.append(last["search_time"])
            arr = np.array(times, dtype=float)
            time_stats[name] = {
                "mean": float(arr.mean()),
                "min": float(arr.min()),
                "max": float(arr.max()),
                "std": float(arr.std()),
                "iterations": iters,
            }
            explored[name] = last["explored_nodes_count"]
            lengths[name] = last["path_length"]
            found[name] = last["found_solution"]
            space[name] = self._measure_peak_memory(name, maze_matrix, start_point, end_point)

        recommendations = self._build_recommendations(normalized, time_stats, explored, lengths, found)
        report = self._format_report(normalized, time_stats, explored, lengths, found, space, iters)
        return {
            "success": True,
            "error": None,
            "algorithms": normalized,
            "iterations": iters,
            "time_statistics": time_stats,
            "explored_nodes_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "space_usage_bytes": space,
            "space_complexity": {n: self.THEORETICAL_COMPLEXITY[n] for n in normalized},
            "recommendations": recommendations,
            "report": report,
        }

    def _measure_peak_memory(self, name, maze_matrix, start_point, end_point):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        try:
            self.path_finder.solve(name, maze_matrix, start_point, end_point)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _build_recommendations(names, times, explored, lengths, found):
        recs = []
        solved = [n for n in names if found[n]]
        if not solved:
            return ["No algorithm found a path between start and end; verify maze connectivity and endpoint positions."]

        shortest = min(lengths[n] for n in solved)
        shortest_algs = [n for n in solved if lengths[n] == shortest]
        if "bfs" in solved or "astar" in solved:
            names_txt = ", ".join(n.upper() for n in shortest_algs)
            recs.append(
                f"Shortest path on this maze has {shortest} cells; {names_txt} returned an optimal path. "
                "Use BFS or A* when the shortest path is required."
            )
        if "dfs" in solved and lengths["dfs"] > shortest:
            recs.append(
                f"DFS returned a path of {lengths['dfs']} cells, {lengths['dfs'] - shortest} longer than the shortest; "
                "DFS suits single-path mazes where any valid route is acceptable."
            )
        elif "dfs" in solved:
            recs.append("DFS happened to find a shortest path here, but this is not guaranteed on other mazes.")

        fastest = min(solved, key=lambda n: times[n]["mean"])
        recs.append(
            f"Fastest mean search time: {fastest.upper()} ({times[fastest]['mean'] * 1000:.3f} ms)."
        )

        if "astar" in solved and "bfs" in solved and explored["bfs"] > 0:
            b_count = explored["bfs"]
            a_count = explored["astar"]
            ratio = a_count / b_count
            saving = (1 - ratio) * 100
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {a_count} nodes versus {b_count} for BFS ({saving:.1f}% fewer); "
                    "A* is recommended for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {a_count} nodes versus {b_count} for BFS ({saving:.1f}% fewer); "
                    "on this small or open maze the heuristic gives little advantage, so BFS is an equally suitable choice."
                )

        fewest = min(solved, key=lambda n: explored[n])
        recs.append(f"Fewest nodes explored: {fewest.upper()} ({explored[fewest]} nodes).")

        if "dfs" in solved:
            recs.append("DFS needs the least frontier memory but does not guarantee the shortest path.")
        return recs

    @staticmethod
    def _format_report(names, times, explored, lengths, found, space, iters):
        lines = [
            f"Performance comparison ({iters} iteration(s))",
            "-" * 72,
            f"{'Algorithm':<10}{'Mean time (ms)':>16}{'Explored':>12}{'Path length':>14}{'Peak mem (KB)':>16}{'Found':>8}",
        ]
        for name in names:
            lines.append(
                f"{name.upper():<10}{times[name]['mean'] * 1000:>16.4f}{explored[name]:>12}"
                f"{lengths[name]:>14}{space[name] / 1024:>16.2f}{str(found[name]):>8}"
            )
        return "\n".join(lines)

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "space_usage_bytes": {},
            "space_complexity": {},
            "recommendations": [],
            "report": "",
        }


class ComplexityEvaluator:
    """Scores a maze's complexity from path length, branch points and dead ends."""

    DIFFICULTY_LEVELS = ((50, "easy"), (150, "medium"), (300, "hard"))

    def __init__(self):
        self.evaluation_method = "weighted_structure_score"

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate a maze.

        Score = path_length + 1.5 * branch_points + dead_ends + 0.05 * open_cells.
        If start/end are omitted, the first and last open tiles (row-major) are used.

        Returns:
            dict with keys: success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level, open_cells, rows, columns,
            evaluation_method.
        """
        try:
            grid = ensure_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        open_map = to_open_map(grid)
        open_tiles = [(r, c) for r, row in enumerate(open_map) for c, is_open in enumerate(row) if is_open]
        if not open_tiles:
            return self._failure("maze contains no open paths")

        try:
            start = open_tiles[0] if start_point is None else coordinate_from_input(start_point, "start_point")
            end = open_tiles[-1] if end_point is None else coordinate_from_input(end_point, "end_point")
            check_in_bounds(start, grid.shape, "start_point")
            check_in_bounds(end, grid.shape, "end_point")
            prepare_search(grid, list(start), list(end))
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        search = BFSSolver().solve(grid, list(start), list(end))
        path_length = search["path_length"] if search["found_solution"] else 0

        branch_points = 0
        dead_ends = 0
        for r, c in open_tiles:
            degree = sum(1 for _ in open_neighbors(open_map, r, c))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_cells = len(open_tiles)
        score = round(path_length * 1.0 + branch_points * 1.5 + dead_ends * 1.0 + open_cells * 0.05, 2)

        level = "expert"
        for threshold, name in self.DIFFICULTY_LEVELS:
            if score < threshold:
                level = name
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "difficulty_level": level,
            "open_cells": int(open_cells),
            "rows": int(grid.shape[0]),
            "columns": int(grid.shape[1]),
            "evaluation_method": self.evaluation_method,
        }

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "open_cells": 0,
            "rows": 0,
            "columns": 0,
            "evaluation_method": None,
        }
