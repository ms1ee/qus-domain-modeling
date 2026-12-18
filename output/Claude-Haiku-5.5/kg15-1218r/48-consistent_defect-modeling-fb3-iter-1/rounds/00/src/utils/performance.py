"""Algorithm performance comparison and maze complexity evaluation."""

import math
import tracemalloc

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import (
    PATH_VALUE,
    iter_neighbors,
    normalize_name,
    validate_search_inputs,
)
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case: explicit stack plus visited matrix and parent map",
    "bfs": "O(V) worst case: queue plus visited matrix and parent map",
    "astar": "O(V) worst case: open priority queue plus g-score, parent and closed sets",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a maze."""

    DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

    def __init__(self):
        self.finder = PathFinder()
        self.last_report = None

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=1):
        """Run each algorithm `iterations` times and build a comparison report.

        Returns a dict with keys: success, algorithms, iterations, time_statistics,
        explored_node_comparison, path_length_comparison, found_solution,
        space_complexity, peak_memory_kb, recommendations, error.
        """
        try:
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                    or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            iterations = int(iterations)
            names = self._normalize_algorithms(algorithms)
            grid, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._failure(str(exc))

        time_statistics = {}
        explored = {}
        lengths = {}
        found = {}
        peak_memory = {}

        for name in names:
            times = []
            last = None
            for _ in range(iterations):
                last = self.finder.solve(name, grid, start, end)
                if last.get("error"):
                    return self._failure(f"{name}: {last['error']}")
                times.append(last["search_time"])
            samples = np.array(times, dtype=float)
            time_statistics[name] = {
                "mean": round(float(samples.mean()), 6),
                "std": round(float(samples.std()), 6),
                "min": round(float(samples.min()), 6),
                "max": round(float(samples.max()), 6),
                "iterations": iterations,
            }
            explored[name] = last["explored_nodes_count"]
            lengths[name] = last["path_length"]
            found[name] = last["found_solution"]
            peak_memory[name] = self._measure_peak_memory(name, grid, start, end)

        recommendations = self._build_recommendations(names, found, lengths, explored, time_statistics)
        report = {
            "success": True,
            "algorithms": names,
            "iterations": iterations,
            "time_statistics": time_statistics,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "space_complexity": {name: SPACE_COMPLEXITY[name] for name in names},
            "peak_memory_kb": peak_memory,
            "recommendations": recommendations,
            "error": None,
        }
        self.last_report = report
        return report

    def _normalize_algorithms(self, algorithms):
        if algorithms is None:
            algorithms = list(self.DEFAULT_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names = []
        for algorithm in algorithms:
            name = normalize_name(algorithm)
            if name not in self.finder.SUPPORTED_ALGORITHMS:
                raise ValueError(f"unsupported algorithm {algorithm!r}")
            if name not in names:
                names.append(name)
        return names

    def _measure_peak_memory(self, name, grid, start, end):
        """Peak extra memory (KB) used by one run of the algorithm."""
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        try:
            baseline = tracemalloc.get_traced_memory()[0]
            self.finder.solve(name, grid, start, end)
            _, peak = tracemalloc.get_traced_memory()
            return round(max(peak - baseline, 0) / 1024.0, 3)
        finally:
            if not was_tracing:
                tracemalloc.stop()

    @staticmethod
    def _build_recommendations(names, found, lengths, explored, time_statistics):
        successful = [name for name in names if found[name]]
        if not successful:
            return ["No algorithm found a path; verify that start and end are connected."]

        recommendations = []
        shortest = min(lengths[name] for name in successful)
        optimal = [name.upper() for name in successful if lengths[name] == shortest]
        recommendations.append(
            f"Shortest path length is {shortest} cells, found by {', '.join(optimal)}. "
            f"Use BFS or A* when path optimality is required."
        )

        if "dfs" in successful and lengths["dfs"] > shortest:
            recommendations.append(
                f"DFS path is {lengths['dfs'] - shortest} cells longer than the optimum; "
                f"DFS suits single-path scenarios where low memory use matters."
            )

        fastest = min(successful, key=lambda n: time_statistics[n]["mean"])
        recommendations.append(
            f"Fastest mean search time on this maze: {fastest.upper()} "
            f"({time_statistics[fastest]['mean']:.6f} s)."
        )

        fewest = min(successful, key=lambda n: explored[n])
        recommendations.append(
            f"{fewest.upper()} explored the fewest nodes ({explored[fewest]})."
        )

        if "astar" in successful and "bfs" in successful and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= 0.8:
                recommendations.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored; A* is preferable for "
                    f"large or complex mazes."
                )
            else:
                recommendations.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored on this maze; its advantage "
                    f"is limited, so BFS is adequate for small or simple mazes."
                )
        return recommendations

    @staticmethod
    def _failure(message):
        return {
            "success": False,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "space_complexity": {},
            "peak_memory_kb": {},
            "recommendations": [],
            "error": message,
        }


class ComplexityEvaluator:
    """Evaluates the structural complexity of a maze."""

    def __init__(self):
        self.name = "ComplexityEvaluator"

    def evaluate(self, maze_matrix):
        """Compute complexity metrics for a maze.

        Start defaults to the first open cell (row-major) and end to the last
        open cell. Branch points are open cells with 3+ open neighbours; dead
        ends have exactly one open neighbour. Path length is the BFS shortest
        path between start and end (0 if unreachable).

        The complexity score is the branch/dead-end density normalized by the
        logarithm of the open-cell count, so smaller mazes with the same
        density score higher than larger ones.

        Returns a dict with keys: success, complexity_score, path_length,
        branch_point_count, dead_end_count, difficulty_level, open_cell_count,
        start_point, end_point, error.
        """
        try:
            grid = maze_matrix
            if not isinstance(grid, np.ndarray) or grid.ndim != 2 or grid.size == 0:
                raise ValueError("maze_matrix must be a non-empty 2D numpy.ndarray")
            if not np.isin(grid, (0, 1)).all():
                raise ValueError("maze_matrix may only contain 0 (path) and 1 (wall) values")
            open_mask = grid == PATH_VALUE
            open_cells = int(open_mask.sum())
            if open_cells == 0:
                raise ValueError("maze has no path cells")

            branch_points = 0
            dead_ends = 0
            for row, col in np.argwhere(open_mask):
                node = (int(row), int(col))
                degree = sum(1 for n in iter_neighbors(node, grid.shape) if grid[n] == PATH_VALUE)
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            coords = np.argwhere(open_mask)
            start = (int(coords[0][0]), int(coords[0][1]))
            end = (int(coords[-1][0]), int(coords[-1][1]))
            path_result = BFSSolver().solve(grid, list(start), list(end))
            path_length = path_result["path_length"]

            density = (branch_points + dead_ends) / open_cells
            score = 100.0 * density / math.log10(open_cells + 10)
            return {
                "success": True,
                "complexity_score": round(score, 4),
                "path_length": int(path_length),
                "branch_point_count": branch_points,
                "dead_end_count": dead_ends,
                "difficulty_level": self._difficulty(path_length),
                "open_cell_count": open_cells,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "error": None,
            }
        except ValueError as exc:
            return {
                "success": False,
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": 0,
                "dead_end_count": 0,
                "difficulty_level": None,
                "open_cell_count": 0,
                "start_point": None,
                "end_point": None,
                "error": str(exc),
            }

    @staticmethod
    def _difficulty(path_length):
        if path_length <= 20:
            return "Easy"
        if path_length <= 50:
            return "Medium"
        if path_length <= 120:
            return "Hard"
        return "Expert"
