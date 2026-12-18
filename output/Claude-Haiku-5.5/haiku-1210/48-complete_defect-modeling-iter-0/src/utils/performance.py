"""Algorithm performance comparison and maze complexity evaluation."""
import statistics

import numpy as np

from maze_validator import bfs_distances, check_matrix_format, check_point, is_integer
from path_finder import PathFinder

DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")


def _stats(values):
    """Return mean/min/max/std summary for a list of numbers."""
    return {
        "mean": statistics.fmean(values),
        "min": min(values),
        "max": max(values),
        "std": statistics.pstdev(values) if len(values) > 1 else 0.0,
    }


class PerformanceAnalyzer:
    """Runs multiple pathfinding algorithms on the same maze and compares them."""

    def __init__(self):
        self.path_finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=3):
        """Compare pathfinding algorithms.

        Args:
            maze_matrix: numpy array of 0/1.
            start_point, end_point: [row, col] matrix coordinates.
            algorithms: list of "dfs", "bfs", "astar" (default: all three).
            iterations: number of timed runs per algorithm.

        Returns:
            dict with keys time_statistics, explored_node_counts, path_lengths,
            found_solution, recommendations (list[str]), report (str), error.
        """
        errors = check_matrix_format(maze_matrix)
        if errors:
            return self._error(errors[0])
        if algorithms is None:
            algorithms = list(DEFAULT_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of algorithm names")
        names = []
        for algo in algorithms:
            name = algo.lower() if isinstance(algo, str) else None
            if name not in self.path_finder.available_algorithms():
                return self._error(f"unsupported algorithm {algo!r}")
            if name not in names:
                names.append(name)
        if not is_integer(iterations) or iterations < 1:
            return self._error("iterations must be a positive integer")
        start, err = check_point(maze_matrix, start_point, "start_point")
        if err:
            return self._error(err)
        end, err = check_point(maze_matrix, end_point, "end_point")
        if err:
            return self._error(err)

        time_stats, explored_stats, path_lengths, found_map = {}, {}, {}, {}
        for name in names:
            times, explored, lengths = [], [], []
            found_all = True
            for _ in range(iterations):
                res = self.path_finder.solve(name, maze_matrix, start, end)
                if res["error"]:
                    return self._error(res["error"])
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
                found_all = found_all and res["found_solution"]
            time_stats[name] = _stats(times)
            explored_stats[name] = _stats(explored)
            path_lengths[name] = lengths[-1]
            found_map[name] = found_all

        recommendations = self._recommend(names, time_stats, explored_stats, path_lengths, found_map)
        report = self._format_report(names, iterations, time_stats, explored_stats, path_lengths, found_map,
                                     recommendations)
        return {
            "time_statistics": time_stats,
            "explored_node_counts": explored_stats,
            "path_lengths": path_lengths,
            "found_solution": found_map,
            "recommendations": recommendations,
            "report": report,
            "error": None,
        }

    @staticmethod
    def _recommend(names, time_stats, explored_stats, path_lengths, found_map):
        found = [n for n in names if found_map[n]]
        if not found:
            return ["No algorithm found a path between start and end; check maze connectivity."]
        recs = []
        fastest = min(found, key=lambda n: time_stats[n]["mean"])
        recs.append(f"Fastest on this maze: {fastest} (mean {time_stats[fastest]['mean']:.6f}s).")
        fewest = min(found, key=lambda n: explored_stats[n]["mean"])
        recs.append(f"Fewest nodes explored: {fewest} (mean {explored_stats[fewest]['mean']:.1f}).")
        shortest_len = min(path_lengths[n] for n in found)
        optimal = [n for n in found if path_lengths[n] == shortest_len]
        recs.append(f"Shortest path length: {shortest_len} (found by {', '.join(optimal)}).")
        best = min(optimal, key=lambda n: explored_stats[n]["mean"])
        recs.append(f"Recommended algorithm for this maze: {best}.")
        longer = [n for n in found if path_lengths[n] > shortest_len]
        if longer:
            recs.append(f"Not optimal for path length: {', '.join(longer)}; prefer bfs or astar when the shortest path matters.")
        if "astar" in found and "bfs" in found and explored_stats["bfs"]["mean"] > 0:
            ratio = explored_stats["astar"]["mean"] / explored_stats["bfs"]["mean"]
            recs.append(f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS.")
        return recs

    @staticmethod
    def _format_report(names, iterations, time_stats, explored_stats, path_lengths, found_map, recs):
        lines = [f"Performance comparison ({iterations} iteration(s))", "-" * 52]
        lines.append(f"{'algorithm':<10}{'mean time (s)':>16}{'explored (mean)':>18}{'path length':>14}{'found':>8}")
        for n in names:
            lines.append(
                f"{n:<10}{time_stats[n]['mean']:>16.6f}{explored_stats[n]['mean']:>18.1f}"
                f"{path_lengths[n]:>14d}{str(found_map[n]):>8}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {r}" for r in recs)
        return "\n".join(lines)

    @staticmethod
    def _error(message):
        return {
            "time_statistics": {},
            "explored_node_counts": {},
            "path_lengths": {},
            "found_solution": {},
            "recommendations": [],
            "report": "",
            "error": message,
        }


class ComplexityEvaluator:
    """Evaluates structural complexity of a maze."""

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Assess a maze.

        Args:
            maze_matrix: numpy array of 0/1.
            start_point: optional [row, col]; defaults to the first open cell.
            end_point: optional [row, col]; defaults to the cell farthest from start.

        Returns:
            dict with complexity_score (float 0-100), path_length, branch_points,
            dead_ends, difficulty_level, error.
        """
        errors = check_matrix_format(maze_matrix)
        if errors:
            return self._error(errors[0])
        open_mask = maze_matrix == 0
        total = int(np.count_nonzero(open_mask))
        if total == 0:
            return self._error("maze has no open cells")

        if start_point is None:
            r0, c0 = np.argwhere(open_mask)[0]
            start = [int(r0), int(c0)]
        else:
            start, err = check_point(maze_matrix, start_point, "start_point")
            if err:
                return self._error(err)
        dists = bfs_distances(maze_matrix, tuple(start))

        if end_point is None:
            end = max(dists, key=dists.get)
        else:
            end, err = check_point(maze_matrix, end_point, "end_point")
            if err:
                return self._error(err)
            if tuple(end) not in dists:
                return self._error("end_point is not reachable from start_point")
            end = tuple(end)
        path_length = dists[tuple(end)]

        degree = np.zeros(maze_matrix.shape, dtype=np.int64)
        degree[1:, :] += open_mask[:-1, :]
        degree[:-1, :] += open_mask[1:, :]
        degree[:, 1:] += open_mask[:, :-1]
        degree[:, :-1] += open_mask[:, 1:]
        degree[~open_mask] = 0
        branch_points = int(np.count_nonzero(degree >= 3))
        dead_ends = int(np.count_nonzero(degree == 1))

        path_ratio = min(1.0, (path_length / total) * 5.0)
        branch_ratio = min(1.0, (branch_points / total) * 5.0)
        dead_ratio = min(1.0, (dead_ends / total) * 5.0)
        score = round(100.0 * (0.5 * path_ratio + 0.25 * branch_ratio + 0.25 * dead_ratio), 2)

        if score < 25:
            difficulty = "Easy"
        elif score < 50:
            difficulty = "Medium"
        elif score < 75:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        return {
            "complexity_score": float(score),
            "path_length": int(path_length),
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": difficulty,
            "error": None,
        }

    @staticmethod
    def _error(message):
        return {
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "error": message,
        }
