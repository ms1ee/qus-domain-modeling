"""Algorithm performance comparison and maze complexity evaluation."""

from collections import deque

import numpy as np

from grid_utils import normalize_coordinate, neighbors, open_mask_from
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
SHORTEST_PATH_ALGORITHMS = ("bfs", "astar")


def _failure(message):
    return {"success": False, "error": message}


def _mean(values):
    return float(sum(values) / len(values))


def _bfs_distances(open_mask, start):
    """Return a dict mapping every reachable node to its BFS distance from start."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nb in neighbors(open_mask, node):
            if nb not in distances:
                distances[nb] = distances[node] + 1
                queue.append(nb)
    return distances


class PerformanceAnalyzer:
    """Compares path-finding algorithms and evaluates maze complexity."""

    def __init__(self, iterations=3):
        self.iterations = iterations
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=None):
        """Run each algorithm several times and build a comparison report.

        Returns a dict with success (bool) and, on success:
          time_statistics: {algorithm: {"mean", "min", "max"}} in seconds
          explored_nodes_comparison: {algorithm: mean explored node count}
          path_length_comparison: {algorithm: path length (steps)}
          solutions_found: {algorithm: bool}
          recommendations: list[str]
          recommendation: str (recommendations joined into one sentence block)
          report: str (human-readable report)
        On invalid input the dict contains success=False and error.
        """
        runs = self.iterations if iterations is None else iterations
        if isinstance(runs, bool) or not isinstance(runs, (int, np.integer)) or runs < 1:
            return _failure("iterations must be a positive integer")
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return _failure("algorithms must be a non-empty list of algorithm names")

        names = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str) or algorithm.lower() not in SUPPORTED_ALGORITHMS:
                return _failure(
                    f"unsupported algorithm {algorithm!r}; choose from {', '.join(SUPPORTED_ALGORITHMS)}"
                )
            if algorithm.lower() not in names:
                names.append(algorithm.lower())

        time_stats, explored, lengths, found_map = {}, {}, {}, {}
        for name in names:
            times, counts, lens = [], [], []
            found = False
            for _ in range(int(runs)):
                res = self.finder.solve(name, maze_matrix, start_point, end_point)
                if res.get("error"):
                    return _failure(f"{name}: {res['error']}")
                times.append(res["search_time"])
                counts.append(res["explored_nodes_count"])
                lens.append(res["path_length"])
                found = res["found_solution"]
            time_stats[name] = {"mean": _mean(times), "min": min(times), "max": max(times)}
            explored[name] = _mean(counts)
            lengths[name] = int(lens[-1])
            found_map[name] = found

        recs = self._recommendations(names, time_stats, explored, lengths, found_map)
        report = self._format_report(names, time_stats, explored, lengths, found_map, int(runs))
        return {
            "success": True,
            "time_statistics": time_stats,
            "explored_nodes_comparison": explored,
            "path_length_comparison": lengths,
            "solutions_found": found_map,
            "recommendations": recs,
            "recommendation": " ".join(recs),
            "report": report,
        }

    @staticmethod
    def _recommendations(names, time_stats, explored, lengths, found_map):
        recs = []
        found_names = [n for n in names if found_map[n]]
        if not found_names:
            recs.append(
                "No algorithm found a path between the given start and end points; "
                "check maze connectivity with MazeValidator."
            )
            return recs

        fastest = min(found_names, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Fastest on this maze: {fastest} (mean {time_stats[fastest]['mean']:.6f} s)."
        )
        most_efficient = min(found_names, key=lambda n: explored[n])
        recs.append(
            f"Fewest nodes explored: {most_efficient} (mean {explored[most_efficient]:.1f} nodes)."
        )
        shortest = min(lengths[n] for n in found_names)
        optimal = [n for n in found_names if lengths[n] == shortest]
        recs.append(f"Shortest path length: {shortest} steps, found by {', '.join(optimal)}.")
        if "dfs" in found_names and lengths["dfs"] > shortest:
            recs.append(
                "DFS paths are not guaranteed to be shortest; use bfs or astar when optimality matters."
            )
        if "bfs" in found_names and "astar" in found_names:
            if explored["astar"] < explored["bfs"]:
                recs.append("astar explores fewer nodes than bfs here; prefer astar for complex mazes.")
            else:
                recs.append("bfs explores no more nodes than astar here; bfs is a sound choice for this maze.")
        recs.append(
            "DFS uses the least memory and suits single-path mazes; prefer astar for large or complex mazes."
        )
        return recs

    @staticmethod
    def _format_report(names, time_stats, explored, lengths, found_map, runs):
        lines = [f"Performance comparison ({runs} iteration(s) per algorithm)", "-" * 60]
        lines.append(f"{'algorithm':<10}{'mean time (s)':>16}{'explored':>12}{'path len':>12}{'found':>8}")
        for name in names:
            lines.append(
                f"{name:<10}{time_stats[name]['mean']:>16.6f}{explored[name]:>12.1f}"
                f"{lengths[name]:>12d}{str(found_map[name]):>8}"
            )
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        Path length is the BFS distance from start to end (defaults: start is
        the first open cell in row-major order, end is the reachable cell
        farthest from start). Branch points are open cells with 3+ open
        neighbours; dead ends have exactly 1.

        complexity_score is 0-100 and combines the relative path length
        (60% weight) with the relative junction density (40% weight).

        Returns a dict with success, complexity_score, path_length,
        branch_point_count, dead_end_count, difficulty_level, open_cell_count,
        start_point, end_point, or success=False with error.
        """
        try:
            open_mask = open_mask_from(maze_matrix)
        except ValueError as exc:
            return _failure(str(exc))

        open_cells = np.argwhere(open_mask)
        if open_cells.size == 0:
            return _failure("maze has no open cells")
        shape = open_mask.shape

        try:
            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = normalize_coordinate(start_point, shape, "start point")
                if not open_mask[start]:
                    return _failure(f"start point [{start[0]}, {start[1]}] is a wall")
            distances = _bfs_distances(open_mask, start)
            if end_point is None:
                end = max(distances, key=distances.get)
            else:
                end = normalize_coordinate(end_point, shape, "end point")
                if end not in distances:
                    return _failure("end point is unreachable from start point")
        except ValueError as exc:
            return _failure(str(exc))

        path_length = distances[end]
        branch_count = 0
        dead_end_count = 0
        for row, col in open_cells:
            degree = sum(1 for _ in neighbors(open_mask, (int(row), int(col))))
            if degree >= 3:
                branch_count += 1
            elif degree == 1:
                dead_end_count += 1

        n_open = len(open_cells)
        path_ratio = path_length / n_open
        junction_ratio = (branch_count + dead_end_count) / n_open
        score = round(
            100.0 * (0.6 * min(1.0, path_ratio * 2.0) + 0.4 * min(1.0, junction_ratio * 2.0)),
            2,
        )
        if score < 25:
            level = "easy"
        elif score < 50:
            level = "medium"
        elif score < 75:
            level = "hard"
        else:
            level = "expert"

        return {
            "success": True,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_point_count": int(branch_count),
            "dead_end_count": int(dead_end_count),
            "difficulty_level": level,
            "open_cell_count": int(n_open),
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
        }
