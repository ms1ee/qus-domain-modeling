"""Algorithm comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from config import DIFFICULTY_THRESHOLDS, PATH_VALUE
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.grid import normalize_point


SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case; the stack holds one branch, roughly O(depth) on tree-like mazes",
    "bfs": "O(V) worst case; the queue holds the whole search frontier",
    "astar": "O(V) worst case; the open heap plus the g-score map",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    # ----- algorithm comparison -----------------------------------------
    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm `iterations` times and build a comparison report.

        Returns a dict with keys: success, error, results, space_complexity,
        report (text), recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "results": {},
            "space_complexity": {},
            "report": "",
            "recommendations": [],
        }
        try:
            errors = MazeValidator().check_structure(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
                raise ValueError("algorithms must be a non-empty list, e.g. ['dfs', 'bfs', 'astar']")
            names = []
            for algo in algorithms:
                name = algo.lower() if isinstance(algo, str) else None
                if name not in PathFinder.SUPPORTED_ALGORITHMS:
                    raise ValueError(f"unsupported algorithm {algo!r}; choose from {PathFinder.SUPPORTED_ALGORITHMS}")
                if name not in names:
                    names.append(name)
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError(f"iterations must be a positive integer, got {iterations!r}")
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
        except ValueError as exc:
            report["error"] = str(exc)
            return report

        for name in names:
            runs = []
            for _ in range(int(iterations)):
                run = self._finder.solve(name, maze_matrix, start, end)
                if not run["success"]:
                    report["error"] = run["error"]
                    return report
                runs.append(run)
            peak = self._measure_peak_memory(name, maze_matrix, start, end)
            report["results"][name] = self._summarize(runs, peak)
            report["space_complexity"][name] = SPACE_COMPLEXITY[name]

        report["report"] = self._format_report(report["results"], names, int(iterations))
        report["recommendations"] = self._recommend(report["results"])
        report["success"] = True
        return report

    def _measure_peak_memory(self, name, maze_matrix, start, end):
        if tracemalloc.is_tracing():
            return 0
        tracemalloc.start()
        try:
            self._finder.solve(name, maze_matrix, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _summarize(runs, peak):
        times = [r["search_time"] for r in runs]
        explored = [r["explored_nodes_count"] for r in runs]
        return {
            "found_solution": all(r["found_solution"] for r in runs),
            "path_length": runs[0]["path_length"],
            "explored_nodes_count": runs[0]["explored_nodes_count"],
            "mean_explored_nodes": float(np.mean(explored)),
            "mean_search_time": float(np.mean(times)),
            "min_search_time": float(np.min(times)),
            "max_search_time": float(np.max(times)),
            "std_search_time": float(np.std(times)),
            "peak_memory_bytes": int(peak),
            "iterations": len(runs),
        }

    @staticmethod
    def _format_report(results, names, iterations):
        lines = [
            "Algorithm performance comparison",
            f"Iterations per algorithm: {iterations}",
            f"{'Algorithm':<10}{'Found':<8}{'PathLen':<10}{'Explored':<12}"
            f"{'MeanTime(s)':<15}{'PeakMem(B)':<12}",
        ]
        for name in names:
            s = results[name]
            lines.append(
                f"{name.upper():<10}{str(s['found_solution']):<8}{s['path_length']:<10}"
                f"{s['mean_explored_nodes']:<12.1f}{s['mean_search_time']:<15.6f}{s['peak_memory_bytes']:<12}"
            )
        return "\n".join(lines)

    @staticmethod
    def _recommend(results):
        found = [n for n, s in results.items() if s["found_solution"]]
        if not found:
            return [
                "No algorithm found a path between the start and end points; "
                "check maze connectivity with MazeValidator before solving."
            ]
        recs = []
        shortest = min(results[n]["path_length"] for n in found)
        optimal = [n for n in found if results[n]["path_length"] == shortest]
        recs.append(
            f"Shortest path: {', '.join(n.upper() for n in optimal)} found a path of {shortest} cells; "
            "BFS and A* guarantee this optimal length, so use them when the shortest route matters."
        )
        for name in found:
            extra = results[name]["path_length"] - shortest
            if extra > 0:
                recs.append(
                    f"{name.upper()} path is {extra} cells longer than the optimum "
                    f"({results[name]['path_length']} vs {shortest}); it suits quickly finding any single path."
                )
        fastest = min(found, key=lambda n: results[n]["mean_search_time"])
        recs.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({results[fastest]['mean_search_time']:.6f} s) on this maze."
        )
        fewest = min(found, key=lambda n: results[n]["mean_explored_nodes"])
        recs.append(
            f"{fewest.upper()} explored the fewest nodes "
            f"({results[fewest]['mean_explored_nodes']:.1f} on average)."
        )
        if "astar" in found and "bfs" in found:
            bfs_explored = results["bfs"]["mean_explored_nodes"]
            astar_explored = results["astar"]["mean_explored_nodes"]
            if bfs_explored > 0:
                ratio = astar_explored / bfs_explored
                if ratio < 0.8:
                    recs.append(
                        f"A* explored {ratio:.0%} of the nodes BFS explored; prefer A* for large or complex mazes."
                    )
                else:
                    recs.append(
                        f"A* explored {ratio:.0%} of BFS's nodes here; on small or simple mazes the heuristic "
                        "gains are limited, so BFS is an adequate choice."
                    )
        memory = {n: results[n]["peak_memory_bytes"] for n in found}
        least = min(memory, key=memory.get)
        recs.append(
            f"{least.upper()} had the lowest peak memory ({memory[least]} bytes); "
            "DFS is the choice when memory is constrained and any path is acceptable."
        )
        return recs

    # ----- complexity evaluation ----------------------------------------
    def evaluate_complexity(self, maze_matrix):
        """Evaluate maze complexity.

        Path length is the BFS path between the first and last passage cells.
        Score = 100 * path_length / (rows * cols); branch points and dead ends are
        reported as statistics but not counted in the score.
        Returns a dict with success, error, complexity_score, difficulty, statistics.
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "statistics": {},
        }
        errors = MazeValidator().check_structure(maze_matrix)
        if errors:
            result["error"] = "; ".join(errors)
            return result

        open_mask = maze_matrix == PATH_VALUE
        open_cells = np.argwhere(open_mask)
        if len(open_cells) == 0:
            result["error"] = "maze has no path cells"
            return result

        rows, cols = maze_matrix.shape
        start = (int(open_cells[0][0]), int(open_cells[0][1]))
        end = (int(open_cells[-1][0]), int(open_cells[-1][1]))
        solution = self._finder.solve("bfs", maze_matrix, start, end)
        path_length = solution["path_length"] if solution["found_solution"] else 0

        padded = np.pad(open_mask.astype(np.int32), 1)
        neighbour_count = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        ) * open_mask
        branch_points = int(np.sum(neighbour_count >= 3))
        dead_ends = int(np.sum(neighbour_count == 1))

        score = round(100.0 * path_length / (rows * cols), 4)
        difficulty = "Hard"
        if score < DIFFICULTY_THRESHOLDS[0]:
            difficulty = "Easy"
        elif score < DIFFICULTY_THRESHOLDS[1]:
            difficulty = "Medium"

        result.update(
            success=True,
            complexity_score=float(score),
            difficulty=difficulty,
            statistics={
                "path_length": int(path_length),
                "path_found": bool(solution["found_solution"]),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "maze_shape": [int(rows), int(cols)],
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
            },
        )
        return result
