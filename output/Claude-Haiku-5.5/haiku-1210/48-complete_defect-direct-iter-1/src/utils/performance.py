"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import PATH_VALUE, parse_point, validate_maze
from path_finder import PathFinder

DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self.path_finder = path_finder if path_finder is not None else PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=1):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: maze matrix (0 = open, 1 = wall).
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of algorithm names (default: dfs, bfs, astar).
            iterations: number of repeated runs per algorithm (positive int).

        Returns:
            dict with success, error, results (per algorithm statistics),
            report (formatted text) and recommendations (list[str]).
        """
        def fail(message):
            return {
                "success": False,
                "error": message,
                "results": {},
                "report": "",
                "recommendations": [],
            }

        try:
            maze = validate_maze(maze_matrix)
            start = parse_point(start_point, "start_point", maze.shape)
            end = parse_point(end_point, "end_point", maze.shape)
        except (TypeError, ValueError) as exc:
            return fail(str(exc))

        if algorithms is None:
            algorithms = list(DEFAULT_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            return fail("algorithms must be a list of algorithm names")
        names = list(dict.fromkeys(str(a).strip().lower() for a in algorithms))
        if not names:
            return fail("algorithms list must not be empty")
        supported = self.path_finder.supported_algorithms()
        unknown = [a for a in names if a not in supported and a not in ("a*", "a_star")]
        if unknown:
            return fail(f"unsupported algorithm(s): {unknown}; choose from {supported}")

        if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return fail("iterations must be a positive integer")

        results = {}
        for name in names:
            times = []
            last = None
            for _ in range(int(iterations)):
                res = self.path_finder.solve(name, maze, start, end)
                if res.get("error"):
                    return fail(f"{name}: {res['error']}")
                times.append(float(res["search_time"]))
                last = res
            results[name] = {
                "found_solution": bool(last["found_solution"]),
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "explored_nodes_count": int(last["explored_nodes_count"]),
                "path_length": int(last["path_length"]),
                "iterations": int(iterations),
            }

        report = self._format_report(results, maze.shape, start, end, int(iterations))
        recommendations = self._recommend(results)
        return {
            "success": True,
            "error": None,
            "results": results,
            "report": report,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix):
        """Evaluate the complexity of a maze.

        Start is the first open cell in row-major order and end is the last one.
        Score (0-100) = 40% path-length ratio + 30% branch-point density
        + 30% dead-end density (each term capped at 1).

        Returns:
            dict with success, error, complexity_score, difficulty, path_length,
            branch_points, dead_ends, open_cells, solvable and statistics.
        """
        def fail(message):
            return {"success": False, "error": message, "complexity_score": None,
                    "difficulty": None, "statistics": {}}

        try:
            maze = validate_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return fail(str(exc))

        open_mask = maze == PATH_VALUE
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            return fail("maze contains no open cells (value 0)")

        coords = np.argwhere(open_mask)
        start = (int(coords[0][0]), int(coords[0][1]))
        end = (int(coords[-1][0]), int(coords[-1][1]))
        res = self.path_finder.solve("bfs", maze, start, end)
        solvable = bool(res["found_solution"])
        path_length = int(res["path_length"]) if solvable else 0

        padded = np.pad(open_mask.astype(np.int32), 1)
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )[open_mask]
        branch_points = int(np.count_nonzero(degree >= 3))
        dead_ends = int(np.count_nonzero(degree == 1))

        path_ratio = path_length / open_cells
        branch_density = branch_points / open_cells
        dead_density = dead_ends / open_cells
        score = 100.0 * (
            0.4 * min(1.0, path_ratio * 3)
            + 0.3 * min(1.0, branch_density * 5)
            + 0.3 * min(1.0, dead_density * 5)
        )
        score = round(score, 2)

        if not solvable:
            difficulty = "unsolvable"
        elif score < 30:
            difficulty = "easy"
        elif score < 55:
            difficulty = "medium"
        elif score < 75:
            difficulty = "hard"
        else:
            difficulty = "expert"

        statistics = {
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "path_ratio": round(path_ratio, 4),
            "branch_density": round(branch_density, 4),
            "dead_end_density": round(dead_density, 4),
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
        }
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "open_cells": open_cells,
            "solvable": solvable,
            "statistics": statistics,
        }

    @staticmethod
    def _format_report(results, shape, start, end, iterations):
        lines = [
            "Algorithm performance report",
            f"Maze shape: {shape[0]} x {shape[1]}",
            f"Start: {list(start)}  End: {list(end)}",
            f"Iterations per algorithm: {iterations}",
            "",
            f"{'Algorithm':<10}{'Found':<8}{'Avg time (s)':<16}{'Min time (s)':<16}"
            f"{'Max time (s)':<16}{'Explored':<12}{'Path length':<12}",
        ]
        for name, r in results.items():
            lines.append(
                f"{name:<10}{str(r['found_solution']):<8}"
                f"{r['avg_search_time']:<16.6f}{r['min_search_time']:<16.6f}"
                f"{r['max_search_time']:<16.6f}{r['explored_nodes_count']:<12}"
                f"{r['path_length']:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def _recommend(results):
        recs = []
        found = {name: r for name, r in results.items() if r["found_solution"]}
        if not found:
            recs.append(
                "No algorithm found a path between start and end; verify maze connectivity."
            )
            return recs

        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        recs.append(
            f"Fastest average search time: {fastest} "
            f"({found[fastest]['avg_search_time']:.6f} s)."
        )

        shortest = min(r["path_length"] for r in found.values())
        optimal = [n for n in found if found[n]["path_length"] == shortest]
        recs.append(
            f"Shortest path length: {shortest} steps (found by: {', '.join(optimal)})."
        )
        for name in found:
            extra = found[name]["path_length"] - shortest
            if extra > 0:
                recs.append(
                    f"{name} returned a path {extra} steps longer than optimal; "
                    "prefer bfs or astar when path quality matters."
                )

        if "astar" in found and "bfs" in found and found["bfs"]["explored_nodes_count"] > 0:
            ratio = found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")
            if ratio < 0.8:
                recs.append(
                    "A* is recommended for large or complex mazes: optimal path with fewer explored nodes."
                )
            else:
                recs.append(
                    "On this maze A* offers little node-count advantage; BFS is a simple optimal choice."
                )

        if "dfs" in found:
            recs.append(
                "DFS uses the least memory but does not guarantee the shortest path; "
                "suitable for single-path scenarios."
            )
        return recs
