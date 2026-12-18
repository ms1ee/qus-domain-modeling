"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import open_neighbors, parse_coordinate, validate_maze_matrix
from path_finder import SUPPORTED_ALGORITHMS, PathFinder

SPACE_COMPLEXITY_SUMMARY = (
    "DFS: O(V) stack plus visited matrix; "
    "BFS: O(V) queue plus parent map and visited matrix; "
    "A*: O(V) priority queue plus g-score and parent maps; "
    "maze storage: O(R x C) for R rows and C columns."
)

ALGORITHM_NOTES = {
    "dfs": (
        "DFS keeps only a stack and visited flags, so memory use is low, but the path it "
        "finds is not guaranteed to be the shortest. Suitable for single-path mazes or "
        "memory-constrained cases."
    ),
    "bfs": (
        "BFS guarantees the shortest path and works well in multi-path mazes, at the cost "
        "of expanding a wide frontier."
    ),
    "astar": (
        "A* guarantees an optimal path while guided by a Manhattan-distance heuristic, "
        "exploring far fewer nodes on large or complex mazes."
    ),
}


class PerformanceAnalyzer:
    """Runs several pathfinding algorithms on one maze and builds a report."""

    def __init__(self, iterations=5, algorithms=None):
        self.iterations = iterations
        self.algorithms = list(algorithms) if algorithms else list(SUPPORTED_ALGORITHMS)

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Compare algorithms on a maze.

        Returns a dict with keys: success, time_statistics, explored_node_counts,
        path_lengths, found_solution, space_complexity, recommendations, error.
        """
        try:
            grid = validate_maze_matrix(maze_matrix)
            start = parse_coordinate(start_point, grid.shape, "start_point")
            end = parse_coordinate(end_point, grid.shape, "end_point")
            algs = self._normalize_algorithms(algorithms)
            iters = self._normalize_iterations(iterations)
        except ValueError as exc:
            return self._error(str(exc))

        self.iterations = iters
        self.algorithms = algs
        finder = PathFinder()
        time_statistics = {}
        explored_counts = {}
        path_lengths = {}
        found = {}

        for alg in algs:
            times = []
            explored = []
            last = None
            for _ in range(iters):
                result = finder.solve(alg, grid, start, end)
                if not result["success"]:
                    return self._error(result["error"])
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
                last = result
            time_statistics[alg] = {
                "mean": float(np.mean(times)),
                "min": float(np.min(times)),
                "max": float(np.max(times)),
                "std": float(np.std(times)),
            }
            explored_counts[alg] = float(np.mean(explored))
            path_lengths[alg] = int(last["path_length"])
            found[alg] = bool(last["found_solution"])

        recommendations = self._recommendations(algs, time_statistics, explored_counts, path_lengths, found)
        return {
            "success": True,
            "algorithms": list(algs),
            "iterations": iters,
            "time_statistics": time_statistics,
            "explored_node_counts": explored_counts,
            "path_lengths": path_lengths,
            "found_solution": found,
            "space_complexity": SPACE_COMPLEXITY_SUMMARY,
            "recommendations": recommendations,
            "error": None,
        }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        result = []
        for name in algorithms:
            if not isinstance(name, str) or name.lower() not in SUPPORTED_ALGORITHMS:
                raise ValueError(
                    f"unsupported algorithm '{name}'; choose from {SUPPORTED_ALGORITHMS}"
                )
            key = name.lower()
            if key not in result:
                result.append(key)
        return result

    @staticmethod
    def _normalize_iterations(iterations):
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise ValueError("iterations must be an integer")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    @staticmethod
    def _recommendations(algs, time_statistics, explored, lengths, found):
        found_algs = [a for a in algs if found[a]]
        if not found_algs:
            return [
                "No algorithm found a path between the given points; "
                "check maze connectivity and the endpoints."
            ]

        recs = []
        fastest = min(found_algs, key=lambda a: time_statistics[a]["mean"])
        recs.append(
            f"Fastest on this maze: {fastest.upper()} "
            f"(mean {time_statistics[fastest]['mean']:.6f} s). "
            "Use it when a quick single answer is needed."
        )

        shortest = min(lengths[a] for a in found_algs)
        optimal = [a for a in found_algs if lengths[a] == shortest]
        recs.append(
            f"Shortest path length is {shortest}, found by "
            f"{', '.join(a.upper() for a in optimal)}. "
            "BFS and A* guarantee the shortest path; prefer them when optimality matters."
        )
        if "dfs" in found_algs and lengths["dfs"] > shortest:
            recs.append(
                f"DFS path length {lengths['dfs']} exceeds the shortest length {shortest}; "
                "use BFS or A* when path optimality is required."
            )

        fewest = min(found_algs, key=lambda a: explored[a])
        recs.append(
            f"{fewest.upper()} explored the fewest nodes ({explored[fewest]:.1f} on average)."
        )

        if "bfs" in found_algs and "astar" in found_algs and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio < 1.0:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; "
                    "prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    "On this maze A* did not reduce exploration relative to BFS; "
                    "BFS is adequate here."
                )

        for alg in algs:
            if found[alg] and alg in ALGORITHM_NOTES:
                recs.append(f"{alg.upper()}: {ALGORITHM_NOTES[alg]}")
        return recs

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_counts": {},
            "path_lengths": {},
            "found_solution": {},
            "space_complexity": SPACE_COMPLEXITY_SUMMARY,
            "recommendations": [],
            "error": message,
        }


class ComplexityEvaluator:
    """Scores a maze by path length, branch points, and dead ends."""

    DIFFICULTY_THRESHOLDS = ((15.0, "easy"), (35.0, "medium"), (70.0, "hard"))

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        Returns a dict with keys: success, complexity_score, path_length,
        branch_point_count, dead_end_count, difficulty_level, error.
        """
        try:
            grid = validate_maze_matrix(maze_matrix)
        except ValueError as exc:
            return self._error(str(exc))

        rows, cols = grid.shape
        open_points = np.argwhere(grid == 0)
        if open_points.size == 0:
            return self._error("maze has no open cells")
        first = (int(open_points[0][0]), int(open_points[0][1]))
        last = (int(open_points[-1][0]), int(open_points[-1][1]))

        try:
            if start_point is None:
                start = (0, 0) if grid[0, 0] == 0 else first
            else:
                start = parse_coordinate(start_point, grid.shape, "start_point")
            if end_point is None:
                end = (rows - 1, cols - 1) if grid[rows - 1, cols - 1] == 0 else last
            else:
                end = parse_coordinate(end_point, grid.shape, "end_point")
        except ValueError as exc:
            return self._error(str(exc))

        branch_count = 0
        dead_end_count = 0
        for row, col in open_points:
            degree = len(open_neighbors(grid, int(row), int(col)))
            if degree >= 3:
                branch_count += 1
            elif degree == 1:
                dead_end_count += 1

        result = PathFinder().solve("bfs", grid, start, end)
        path_length = int(result["path_length"]) if result["found_solution"] else 0

        score = round(0.5 * path_length + 0.3 * branch_count + 0.2 * dead_end_count, 2)
        difficulty = "expert"
        for threshold, label in self.DIFFICULTY_THRESHOLDS:
            if score < threshold:
                difficulty = label
                break

        return {
            "success": True,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_point_count": int(branch_count),
            "dead_end_count": int(dead_end_count),
            "difficulty_level": difficulty,
            "error": None,
        }

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "difficulty_level": "unknown",
            "error": message,
        }
