"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.grid_utils import bfs_distances, open_neighbors, prepare_problem, to_maze_array
from config import (
    COMPLEXITY_WEIGHT_DENSITY,
    COMPLEXITY_WEIGHT_JUNCTION,
    DEFAULT_ITERATIONS,
    DIFFICULTY_THRESHOLDS,
    DIFFICULTY_TOP_LABEL,
    PATH_VALUE,
    SUPPORTED_SOLVERS,
)
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V): explicit stack plus visited set and parent map in the worst case",
    "bfs": "O(V): FIFO queue (can hold a whole frontier) plus visited set and parent map",
    "astar": "O(V): open heap plus g-score, closed set and parent map",
}


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        """Create an analyzer backed by a PathFinder."""
        self._finder = PathFinder()

    @staticmethod
    def _error(message):
        """Build a failure report with all expected keys present."""
        return {
            "success": False,
            "error": message,
            "results": {},
            "time_comparison": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
            "report": f"Comparison failed: {message}",
        }

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run each algorithm several times and compare the results.

        Args:
            maze_matrix: 2-D maze (0 = path, 1 = wall).
            start_point: [row, col].
            end_point: [row, col].
            algorithms: list of "dfs", "bfs", "astar" (default: all).
            iterations: number of timed runs per algorithm (positive int).

        Returns:
            dict with success, error, results (per-algorithm statistics),
            time_comparison, explored_nodes_comparison, path_length_comparison,
            space_complexity, recommendations (list of str) and report (str).
        """
        if algorithms is None:
            algorithms = list(SUPPORTED_SOLVERS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        try:
            if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)) \
                    or iterations < 1:
                raise ValueError(f"iterations must be a positive integer, got {iterations!r}")
            names = []
            for item in algorithms:
                name = str(item).lower()
                if name not in SUPPORTED_SOLVERS:
                    raise ValueError(
                        f"unsupported algorithm {item!r}; choose from {SUPPORTED_SOLVERS}"
                    )
                if name not in names:
                    names.append(name)
            if not names:
                raise ValueError("at least one algorithm must be specified")
            arr, start, end = prepare_problem(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error(str(exc))

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                res = self._finder.solve(name, arr, start, end)
                if res["error"]:
                    return self._error(res["error"])
                times.append(res["search_time"])
                last = res
            times_arr = np.asarray(times, dtype=float)
            results[name] = {
                "algorithm": name,
                "found_solution": bool(last["found_solution"]),
                "avg_time": float(times_arr.mean()),
                "min_time": float(times_arr.min()),
                "max_time": float(times_arr.max()),
                "std_time": float(times_arr.std()),
                "explored_nodes": int(last["explored_nodes_count"]),
                "path_length": int(last["path_length"]),
                "space_complexity": SPACE_COMPLEXITY[name],
            }

        recommendations = self._recommend(results)
        return {
            "success": True,
            "error": None,
            "results": results,
            "time_comparison": {n: round(r["avg_time"], 6) for n, r in results.items()},
            "explored_nodes_comparison": {n: r["explored_nodes"] for n, r in results.items()},
            "path_length_comparison": {n: r["path_length"] for n, r in results.items()},
            "space_complexity": {n: SPACE_COMPLEXITY[n] for n in names},
            "recommendations": recommendations,
            "report": self._format_report(results, int(iterations)),
        }

    @staticmethod
    def _recommend(results):
        """Derive algorithm recommendations from the measured results."""
        found = {n: r for n, r in results.items() if r["found_solution"]}
        if not found:
            return [
                "No algorithm found a path; verify that the maze is connected between "
                "start_point and end_point (MazeValidator can check this)."
            ]
        recs = []
        fastest = min(found, key=lambda n: found[n]["avg_time"])
        recs.append(
            f"Fastest on this maze: {fastest} (average {found[fastest]['avg_time']:.6f}s)."
        )
        fewest = min(found, key=lambda n: found[n]["explored_nodes"])
        recs.append(
            f"Fewest explored nodes: {fewest} ({found[fewest]['explored_nodes']} nodes)."
        )
        optimal = min(r["path_length"] for r in found.values())

        if "bfs" in found and "astar" in found:
            b, a = found["bfs"], found["astar"]
            if a["explored_nodes"] < b["explored_nodes"]:
                ratio = 100.0 * a["explored_nodes"] / max(1, b["explored_nodes"])
                recs.append(
                    f"A* explored {ratio:.1f}% of the nodes BFS explored while returning "
                    f"the same shortest length ({optimal}); prefer A* for larger or "
                    f"complex mazes."
                )
            else:
                recs.append(
                    f"On this maze A* explored no fewer nodes than BFS "
                    f"({a['explored_nodes']} vs {b['explored_nodes']}); BFS is a simple, "
                    f"reliable choice for shortest paths in small mazes."
                )
        if "bfs" in found and found["bfs"]["path_length"] == optimal:
            recs.append(
                f"BFS returned the shortest path (length {optimal}); use BFS when the "
                f"optimal route is required and the maze has multiple paths."
            )
        if "dfs" in found:
            dfs_len = found["dfs"]["path_length"]
            if dfs_len > optimal:
                recs.append(
                    f"DFS returned length {dfs_len} versus the optimal {optimal}; use DFS "
                    f"only when any valid path is sufficient and memory is limited."
                )
            else:
                recs.append(
                    "DFS matched the optimal length on this maze, but this is not guaranteed "
                    "in general; prefer BFS or A* when shortest paths are required."
                )
        return recs

    @staticmethod
    def _format_report(results, iterations):
        """Create a plain-text comparison table."""
        lines = [
            "Algorithm performance comparison",
            f"Iterations per algorithm: {iterations}",
            "",
            f"{'algorithm':<10}{'found':<8}{'avg_time(s)':<16}{'explored':<12}{'path_len':<10}",
        ]
        for name, r in results.items():
            lines.append(
                f"{name:<10}{str(r['found_solution']):<8}{r['avg_time']:<16.6f}"
                f"{r['explored_nodes']:<12}{r['path_length']:<10}"
            )
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the structural complexity of a maze.

        The path length is the number of cells on the longest shortest path
        found by a double BFS within the component of the first open cell.
        Branch points (3+ open neighbours) and dead ends (1 open neighbour)
        are counted separately and are not part of the path length.

        Score = 100 * (w_density * path_length / total_cells
                       + w_junction * (branches + dead_ends) / open_cells)

        Returns:
            dict with success, error, complexity_score, difficulty, path_length,
            branch_points, dead_ends, open_cells, total_cells and maze_size.
        """
        try:
            arr = to_maze_array(maze_matrix)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}

        open_cells = [(int(r), int(c)) for r, c in zip(*np.nonzero(arr == PATH_VALUE))]
        if not open_cells:
            return {"success": False, "error": "maze contains no path cells"}

        total_cells = int(arr.size)
        first = open_cells[0]
        dist_a = bfs_distances(arr, first)
        far_a = max(dist_a, key=dist_a.get)
        dist_b = bfs_distances(arr, far_a)
        far_b = max(dist_b, key=dist_b.get)
        path_length = dist_b[far_b] + 1

        branch_points = 0
        dead_ends = 0
        for cell in open_cells:
            degree = sum(1 for _ in open_neighbors(arr, cell))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        density = path_length / total_cells
        junction = (branch_points + dead_ends) / len(open_cells)
        score = round(100.0 * (COMPLEXITY_WEIGHT_DENSITY * density
                               + COMPLEXITY_WEIGHT_JUNCTION * junction), 2)

        difficulty = DIFFICULTY_TOP_LABEL
        for bound, label in DIFFICULTY_THRESHOLDS:
            if score < bound:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": len(open_cells),
            "total_cells": total_cells,
            "maze_size": [int(arr.shape[0]), int(arr.shape[1])],
        }
