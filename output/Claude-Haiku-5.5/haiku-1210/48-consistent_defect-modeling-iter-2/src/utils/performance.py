"""Performance analysis: algorithm comparison and maze complexity evaluation."""
import statistics
import tracemalloc

import numpy as np

from algorithms.grid_utils import DIRECTIONS, coerce_maze_matrix, normalize_coordinate
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case; the explicit path stack holds at most the current path depth",
    "bfs": "O(V) for the queue, parent map and visited matrix",
    "astar": "O(V) for the open heap, g-score map and closed matrix",
}
TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V) with the Manhattan heuristic",
}


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity.

    Attributes:
        iterations: default number of timing iterations.
    """

    def __init__(self, iterations=3):
        self.iterations = iterations
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run several algorithms on the same maze and build a comparison report.

        Args:
            maze_matrix: 2-D array, 0 = path and 1 = wall.
            start_point: [row, col] start coordinate.
            end_point: [row, col] end coordinate.
            algorithms: list of algorithm names ("dfs", "bfs", "astar").
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with success, error, time_statistics, explored_nodes,
            path_length, found_solution, space_complexity, recommendations
            (list of str) and report (text).
        """
        try:
            arr = coerce_maze_matrix(maze_matrix)
            start = normalize_coordinate(start_point, "start_point")
            end = normalize_coordinate(end_point, "end_point")
            names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except (ValueError, TypeError) as exc:
            return self._failure(str(exc))

        time_statistics = {}
        explored = {}
        lengths = {}
        found = {}
        space = {}
        for name in names:
            times = []
            last = None
            for _ in range(runs):
                result = self.path_finder.solve(name, arr, start, end)
                if not result["success"]:
                    return self._failure(result["error"])
                times.append(result["search_time"])
                last = result
            time_statistics[name] = {
                "mean": statistics.fmean(times),
                "min": min(times),
                "max": max(times),
                "stdev": statistics.stdev(times) if len(times) > 1 else 0.0,
                "runs": runs,
            }
            explored[name] = last["explored_nodes_count"]
            lengths[name] = last["path_length"]
            found[name] = last["found_solution"]
            space[name] = {
                "theoretical": SPACE_COMPLEXITY[name],
                "time_complexity": TIME_COMPLEXITY[name],
                "peak_memory_bytes": self._peak_memory(name, arr, start, end),
            }

        recommendations = self._recommendations(names, time_statistics, explored, lengths, found)
        report = self._format_report(names, time_statistics, explored, lengths, found, space, recommendations)
        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "time_statistics": time_statistics,
            "explored_nodes": explored,
            "path_length": lengths,
            "found_solution": found,
            "space_complexity": space,
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        The solution path is found with BFS. Path length counts only the cells
        on the solution path; branch points (open cells with 3 or more open
        neighbours) and dead ends (open cells with exactly one open neighbour)
        are reported separately and are not part of the path length.

        complexity_score = 100 * path_length / total_cells, i.e. the percentage
        of the grid occupied by the solution path. Difficulty: >= 20 hard,
        >= 10 medium, otherwise easy.

        Returns:
            dict with success, error, complexity_score, path_length,
            branch_points, dead_ends, difficulty_level, start_point, end_point,
            solution_found and maze_shape.
        """
        try:
            arr = coerce_maze_matrix(maze_matrix)
            if np.any((arr != 0) & (arr != 1)):
                raise ValueError("maze matrix must contain only 0 (path) and 1 (wall) values")
            open_mask = arr == 0
            open_coords = np.argwhere(open_mask)
            if open_coords.size == 0:
                raise ValueError("maze contains no path cells (value 0)")
            if start_point is None:
                start = (int(open_coords[0][0]), int(open_coords[0][1]))
            else:
                start = normalize_coordinate(start_point, "start_point")
            if end_point is None:
                end = (int(open_coords[-1][0]), int(open_coords[-1][1]))
            else:
                end = normalize_coordinate(end_point, "end_point")
            search = self.path_finder.solve("bfs", arr, start, end)
            if not search["success"]:
                raise ValueError(search["error"])
        except (ValueError, TypeError) as exc:
            return {"success": False, "error": str(exc)}

        rows, cols = arr.shape
        branch_points = 0
        dead_ends = 0
        for r, c in open_coords:
            r, c = int(r), int(c)
            degree = sum(
                1
                for dr, dc in DIRECTIONS
                if 0 <= r + dr < rows and 0 <= c + dc < cols and open_mask[r + dr, c + dc]
            )
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        found = bool(search["found_solution"])
        path_length = int(search["path_length"]) if found else 0
        total_cells = rows * cols
        score = round(100.0 * path_length / total_cells, 2)
        if not found:
            difficulty = "unsolvable"
        elif score >= 20:
            difficulty = "hard"
        elif score >= 10:
            difficulty = "medium"
        else:
            difficulty = "easy"

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "start_point": list(start),
            "end_point": list(end),
            "solution_found": found,
            "maze_shape": [rows, cols],
        }

    def _peak_memory(self, name, arr, start, end):
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            baseline = tracemalloc.get_traced_memory()[0]
            tracemalloc.reset_peak()
            self.path_finder.solve(name, arr, start, end)
            _, peak = tracemalloc.get_traced_memory()
            return int(max(peak - baseline, 0))
        finally:
            if not was_tracing:
                tracemalloc.stop()

    @staticmethod
    def _recommendations(names, time_stats, explored, lengths, found):
        recs = []
        solved = [n for n in names if found[n]]
        if not solved:
            recs.append(
                "No algorithm found a path between start and end; verify connectivity "
                "(for example with MazeValidator) before comparing."
            )
            return recs

        shortest = min(lengths[n] for n in solved)
        optimal = [n for n in solved if lengths[n] == shortest]
        recs.append(
            f"Shortest path length is {shortest} cells, achieved by: "
            f"{', '.join(n.upper() for n in optimal)}."
        )
        if "bfs" in optimal or "astar" in optimal:
            recs.append(
                "BFS guarantees the shortest path and suits multi-path mazes; "
                "A* returns an equally short path using heuristic guidance."
            )

        fastest = min(solved, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({time_stats[fastest]['mean']:.6f} s) on this maze."
        )

        if "bfs" in solved and "astar" in solved and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored; A* is recommended "
                    "for larger or complex mazes where BFS becomes costly."
                )
            else:
                recs.append(
                    f"A* explored {ratio:.0%} of the nodes BFS explored on this maze; BFS is "
                    "simple and sufficient for small mazes, while A* gains more as size grows."
                )

        if "dfs" in solved:
            dfs_len = lengths["dfs"]
            if dfs_len > shortest:
                recs.append(
                    f"DFS path is {dfs_len - shortest} cells longer than the shortest path; "
                    "use DFS when any valid path is acceptable, since it uses the least memory."
                )
            else:
                recs.append(
                    "DFS found a shortest path on this maze, but this is not guaranteed; "
                    "prefer BFS or A* when optimality matters."
                )
        return recs

    @staticmethod
    def _format_report(names, time_stats, explored, lengths, found, space, recs):
        lines = ["Algorithm performance comparison", "-" * 60]
        lines.append(
            f"{'algorithm':<10}{'mean(s)':>12}{'explored':>10}{'path_len':>10}"
            f"{'found':>8}{'peak_KB':>10}"
        )
        for name in names:
            lines.append(
                f"{name:<10}{time_stats[name]['mean']:>12.6f}{explored[name]:>10d}"
                f"{lengths[name]:>10d}{str(found[name]):>8}"
                f"{space[name]['peak_memory_bytes'] / 1024:>10.1f}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recs)
        return "\n".join(lines)

    @staticmethod
    def _normalize_algorithms(algorithms):
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        try:
            items = list(algorithms)
        except TypeError as exc:
            raise TypeError("algorithms must be a list of algorithm names") from exc
        if not items:
            raise ValueError("algorithms must contain at least one algorithm")
        names = []
        for item in items:
            key = PathFinder.normalize_algorithm(item)
            if key is None:
                raise ValueError(
                    f"Unsupported algorithm {item!r}; choose from dfs, bfs, astar"
                )
            if key not in names:
                names.append(key)
        return names

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, (bool, np.bool_)) or not isinstance(
            iterations, (int, np.integer)
        ):
            raise TypeError("iterations must be an integer")
        if iterations < 1:
            raise ValueError("iterations must be at least 1")
        return int(iterations)

    @staticmethod
    def _failure(message):
        return {"success": False, "error": message, "recommendations": []}
