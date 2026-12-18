"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.bfs_solver import BFSSolver, bfs_distances
from algorithms.grid_utils import check_in_bounds, normalize_point
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on one maze.

    Attributes:
        iterations: number of runs per algorithm used in the last comparison.
        algorithms: normalized algorithm names used in the last comparison.
        path_finder: PathFinder used to run the solvers.
    """

    def __init__(self, path_finder=None):
        self.path_finder = path_finder or PathFinder()
        self.iterations = 1
        self.algorithms = []
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=1):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: numpy.ndarray maze.
            start_point: [row, col].
            end_point: [row, col].
            algorithms: list of at least two of "dfs", "bfs", "astar".
            iterations: positive number of runs per algorithm.

        Returns:
            dict with keys success, error, time_statistics (mean/min/max/std per
            algorithm), nodes_explored_comparison, path_length_comparison,
            nodes_ratio_vs_bfs, recommendations (list[str]),
            recommendation (str) and report (multi-line str).
        """

        def failure(message):
            return {
                "success": False,
                "error": message,
                "time_statistics": {},
                "nodes_explored_comparison": {},
                "path_length_comparison": {},
                "nodes_ratio_vs_bfs": {},
                "recommendations": [],
                "recommendation": "",
                "report": f"Comparison failed: {message}",
            }

        errors = self._validator.validate_matrix(maze_matrix)
        if errors:
            return failure("; ".join(errors))
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return failure("iterations must be a positive integer")
        if not isinstance(algorithms, (list, tuple)):
            return failure("algorithms must be a list of algorithm names")

        names = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str) or algorithm.lower() not in PathFinder.SOLVERS:
                return failure(f"unsupported algorithm {algorithm!r}")
            if algorithm.lower() not in names:
                names.append(algorithm.lower())
        if len(names) < 2:
            return failure("at least two distinct algorithms are required for comparison")

        try:
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
            check_in_bounds(start, maze_matrix.shape, "start_point")
            check_in_bounds(end, maze_matrix.shape, "end_point")
        except (TypeError, ValueError) as exc:
            return failure(str(exc))
        if maze_matrix[start] != 0 or maze_matrix[end] != 0:
            return failure("start_point and end_point must be open cells")

        self.algorithms = names
        self.iterations = int(iterations)
        time_stats, nodes, lengths = {}, {}, {}

        for name in names:
            times = []
            last = None
            for _ in range(self.iterations):
                result = self.path_finder.solve(name, maze_matrix, start, end)
                if result["error"]:
                    return failure(f"{name}: {result['error']}")
                if not result["found_solution"]:
                    return failure(f"{name} found no path; comparison requires a solvable maze")
                times.append(result["search_time"])
                last = result
            arr = np.array(times, dtype=float)
            time_stats[name] = {
                "mean": float(arr.mean()),
                "min": float(arr.min()),
                "max": float(arr.max()),
                "std": float(arr.std()),
                "runs": self.iterations,
            }
            nodes[name] = int(last["explored_nodes_count"])
            lengths[name] = int(last["path_length"])

        ratios = {}
        if "bfs" in nodes and nodes["bfs"] > 0:
            ratios = {name: round(nodes[name] / nodes["bfs"], 4) for name in names}

        recommendations = self._build_recommendations(time_stats, nodes, lengths)
        overall = recommendations[-1].replace("Overall recommendation: ", "")
        report = self._format_report(time_stats, nodes, lengths, ratios, recommendations)

        return {
            "success": True,
            "error": None,
            "time_statistics": time_stats,
            "nodes_explored_comparison": nodes,
            "path_length_comparison": lengths,
            "nodes_ratio_vs_bfs": ratios,
            "recommendations": recommendations,
            "recommendation": overall,
            "report": report,
        }

    @staticmethod
    def _build_recommendations(time_stats, nodes, lengths):
        recs = []
        fastest = min(time_stats, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Fastest average search time: {fastest} "
            f"({time_stats[fastest]['mean']:.6f} s)."
        )
        fewest = min(nodes, key=nodes.get)
        recs.append(f"Fewest nodes explored: {fewest} ({nodes[fewest]} nodes).")

        best_length = min(lengths.values())
        optimal = [name for name in lengths if lengths[name] == best_length]
        recs.append(
            f"Shortest path length: {best_length}; found by {', '.join(optimal)}."
        )
        for name in lengths:
            if lengths[name] > best_length:
                recs.append(
                    f"{name} returned a suboptimal path ({lengths[name]} > {best_length}); "
                    "avoid it when the shortest path is required."
                )
        if "astar" in nodes and "bfs" in nodes and nodes["bfs"] > 0:
            saving = 100.0 * (1.0 - nodes["astar"] / nodes["bfs"])
            if saving > 0:
                recs.append(
                    f"A* explored {saving:.1f}% fewer nodes than BFS while keeping "
                    "optimal paths; recommended for large or complex mazes."
                )
            else:
                recs.append("A* did not reduce node expansions on this maze; BFS is comparable here.")
        if "dfs" in nodes:
            recs.append(
                "DFS uses little memory and quickly finds a single path, but it does "
                "not guarantee the shortest one."
            )
        best_optimal = min(optimal, key=lambda n: nodes[n])
        recs.append(
            f"Overall recommendation: use {best_optimal} for shortest paths on this maze."
        )
        return recs

    @staticmethod
    def _format_report(time_stats, nodes, lengths, ratios, recommendations):
        lines = ["Algorithm performance comparison", "=" * 32]
        lines.append("Time statistics (seconds):")
        for name, stats in time_stats.items():
            lines.append(
                f"  {name:<6} mean={stats['mean']:.6f} min={stats['min']:.6f} "
                f"max={stats['max']:.6f} std={stats['std']:.6f} runs={stats['runs']}"
            )
        lines.append("Nodes explored:")
        for name, value in nodes.items():
            ratio_text = f" (ratio vs BFS: {ratios[name]})" if name in ratios else ""
            lines.append(f"  {name:<6} {value}{ratio_text}")
        lines.append("Path length:")
        for name, value in lengths.items():
            lines.append(f"  {name:<6} {value}")
        lines.append("Recommendations:")
        lines.extend(f"  - {text}" for text in recommendations)
        return "\n".join(lines)


class ComplexityEvaluator:
    """Scores the structural complexity of a maze."""

    def __init__(self):
        self._validator = MazeValidator()

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate a maze's complexity.

        Path length is measured between start and end. When they are omitted,
        start is the first open cell in row-major order and end is the open
        cell farthest from it.

        Returns:
            dict with success, error, complexity_score (0-100), path_length,
            branch_points (open cells with 3+ open neighbours), dead_ends
            (open cells with exactly 1 open neighbour) and difficulty_level
            ("easy", "medium", "hard" or "expert").
        """

        def failure(message):
            return {
                "success": False,
                "error": message,
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_points": 0,
                "dead_ends": 0,
                "difficulty_level": "unknown",
            }

        errors = self._validator.validate_matrix(maze_matrix)
        if errors:
            return failure("; ".join(errors))
        open_mask = maze_matrix == 0
        open_count = int(np.count_nonzero(open_mask))
        if open_count == 0:
            return failure("maze contains no open cells")

        padded = np.pad(open_mask.astype(np.int64), 1)
        degree = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        degree = np.where(open_mask, degree, 0)
        branch_points = int(np.count_nonzero(degree >= 3))
        dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

        try:
            if start_point is None:
                first = np.argwhere(open_mask)[0]
                start = (int(first[0]), int(first[1]))
            else:
                start = normalize_point(start_point, "start_point")
                check_in_bounds(start, maze_matrix.shape, "start_point")
            if end_point is None:
                distances = bfs_distances(maze_matrix, start)
                index = np.unravel_index(int(np.argmax(distances)), distances.shape)
                end = (int(index[0]), int(index[1]))
            else:
                end = normalize_point(end_point, "end_point")
                check_in_bounds(end, maze_matrix.shape, "end_point")
        except (TypeError, ValueError) as exc:
            return failure(str(exc))
        if maze_matrix[start] != 0 or maze_matrix[end] != 0:
            return failure("start_point and end_point must be open cells")

        search = BFSSolver().search(maze_matrix, start, end)
        if not search.found:
            return failure("end_point is unreachable from start_point")
        path_length = int(search.path_length)

        ratio_path = path_length / open_count
        ratio_branch = branch_points / open_count
        ratio_dead = dead_ends / open_count
        score = 100.0 * (
            0.5 * min(1.0, ratio_path * 4.0)
            + 0.25 * min(1.0, ratio_branch * 5.0)
            + 0.25 * min(1.0, ratio_dead * 5.0)
        )
        score = round(score, 2)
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
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": level,
        }
