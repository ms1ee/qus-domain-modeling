"""Algorithm performance comparison and maze complexity evaluation."""
import numpy as np

from algorithms.common import (
    MazeInputError,
    farthest_open_cell,
    normalize_point,
    open_neighbors,
    validate_grid,
)
from config import (
    COMPLEXITY_RATIO_SCALES,
    COMPLEXITY_WEIGHTS,
    DEFAULT_ITERATIONS,
    DIFFICULTY_LEVELS,
    PASSAGE,
)
from path_finder import PathFinder


def _default_endpoints(grid, start_point, end_point):
    """Resolve start/end, defaulting to the first open cell and its farthest reachable cell."""
    open_cells = np.argwhere(grid == PASSAGE)
    if open_cells.size == 0:
        raise MazeInputError("maze contains no open cells")
    if start_point is None:
        start = (int(open_cells[0][0]), int(open_cells[0][1]))
    else:
        start = normalize_point(start_point, grid.shape, "start_point")
    if end_point is None:
        end, _ = farthest_open_cell(grid, start)
    else:
        end = normalize_point(end_point, grid.shape, "end_point")
    return start, end


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on a given maze."""

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations=None):
        """Run each algorithm repeatedly and build a comparison report.

        Args:
            maze_matrix: 2-D 0/1 maze.
            start_point: [row, col] start (None selects the first open cell).
            end_point: [row, col] end (None selects the farthest reachable cell).
            algorithms: List of at least two of "dfs", "bfs", "astar".
            iterations: Number of runs per algorithm (defaults to the analyzer setting).

        Returns:
            dict: ``success``, ``error``, ``iterations``, ``algorithms``,
            ``time_statistics`` (mean/min/max seconds per algorithm),
            ``explored_node_counts`` (mean per algorithm), ``path_lengths``,
            ``found_solution`` and ``recommendations`` (list[str]).
        """
        try:
            runs = self.iterations if iterations is None else iterations
            if isinstance(runs, bool) or not isinstance(runs, (int, np.integer)) or runs < 1:
                raise MazeInputError(f"iterations must be a positive integer, got {runs!r}")
            runs = int(runs)
            names = self._normalize_algorithms(algorithms)
            grid = validate_grid(maze_matrix)
            start, end = _default_endpoints(grid, start_point, end_point)

            finder = PathFinder()
            time_stats, explored, lengths, found = {}, {}, {}, {}
            for name in names:
                times, counts = [], []
                last = None
                for _ in range(runs):
                    result = finder.solve(name, grid, start, end)
                    if not result["success"]:
                        raise MazeInputError(result["error"])
                    times.append(result["search_time"])
                    counts.append(result["explored_nodes_count"])
                    last = result
                time_stats[name] = {
                    "mean": float(np.mean(times)),
                    "min": float(np.min(times)),
                    "max": float(np.max(times)),
                }
                explored[name] = float(np.mean(counts))
                lengths[name] = int(last["path_length"])
                found[name] = bool(last["found_solution"])

            return {
                "success": True,
                "error": None,
                "iterations": runs,
                "algorithms": names,
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "time_statistics": time_stats,
                "explored_node_counts": explored,
                "path_lengths": lengths,
                "found_solution": found,
                "recommendations": self._build_recommendations(names, time_stats, explored, lengths, found),
            }
        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "iterations": 0,
                "algorithms": [],
                "time_statistics": {},
                "explored_node_counts": {},
                "path_lengths": {},
                "found_solution": {},
                "recommendations": [],
            }

    @staticmethod
    def _normalize_algorithms(algorithms):
        if not isinstance(algorithms, (list, tuple)):
            raise MazeInputError("algorithms must be a list of algorithm names")
        names = []
        for algo in algorithms:
            if not isinstance(algo, str) or algo.lower() not in PathFinder.SUPPORTED_ALGORITHMS:
                raise MazeInputError(
                    f"unsupported algorithm {algo!r}; choose from {PathFinder.SUPPORTED_ALGORITHMS}"
                )
            key = algo.lower()
            if key not in names:
                names.append(key)
        if len(names) < 2:
            raise MazeInputError("at least two distinct algorithms are required for comparison")
        return names

    @staticmethod
    def _build_recommendations(names, time_stats, explored, lengths, found):
        recs = []
        found_algos = [a for a in names if found[a]]
        if not found_algos:
            return ["No compared algorithm found a path; check that the maze is connected."]

        fastest = min(found_algos, key=lambda a: time_stats[a]["mean"])
        fewest = min(found_algos, key=lambda a: explored[a])
        shortest_len = min(lengths[a] for a in found_algos)
        optimal = [a for a in found_algos if lengths[a] == shortest_len]
        recs.append(f"Fastest search: {fastest} (mean {time_stats[fastest]['mean']:.6f} s)")
        recs.append(f"Fewest explored nodes: {fewest} ({explored[fewest]:.0f} nodes)")
        for algo in found_algos:
            if lengths[algo] > shortest_len:
                recs.append(
                    f"{algo} path is {lengths[algo] - shortest_len} cells longer than the "
                    "shortest path; prefer bfs or astar when optimality matters"
                )
        if "bfs" in explored and "astar" in explored and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"] * 100.0
            recs.append(f"A* explored {ratio:.1f}% of the nodes explored by BFS")
        recommended = min(optimal, key=lambda a: explored[a])
        recs.append(
            f"Recommended algorithm: {recommended} (shortest path with the fewest explored nodes "
            "among optimal solvers)"
        )
        return recs


class ComplexityEvaluator:
    """Score how hard a maze is to solve."""

    SCORING_METHOD = "weighted_ratio"

    def __init__(self, scoring_method=SCORING_METHOD):
        self.scoring_method = scoring_method

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        The score (0-100) is a weighted sum of three capped ratios relative to
        the number of open cells: solution path length, branch points
        (open cells with 3+ open neighbours) and dead ends (open cells with
        exactly one open neighbour).

        Args:
            maze_matrix: 2-D 0/1 maze.
            start_point: Optional [row, col]; default is the first open cell.
            end_point: Optional [row, col]; default is the farthest reachable cell.

        Returns:
            dict: ``success``, ``error``, ``complexity_score``, ``path_length``,
            ``branch_point_count``, ``dead_end_count``, ``open_cell_count``,
            ``difficulty_level``, ``start_point`` and ``end_point``.
        """
        try:
            if self.scoring_method != self.SCORING_METHOD:
                raise MazeInputError(f"unsupported scoring method {self.scoring_method!r}")
            grid = validate_grid(maze_matrix)
            start, end = _default_endpoints(grid, start_point, end_point)
            solved = PathFinder().solve("bfs", grid, start, end)
            if not solved["success"]:
                raise MazeInputError(solved["error"])
            if not solved["found_solution"]:
                raise MazeInputError("no path between start and end; complexity cannot be evaluated")
            path_length = int(solved["path_length"])

            open_cells = np.argwhere(grid == PASSAGE)
            total = len(open_cells)
            branch = dead = 0
            for row, col in open_cells:
                degree = sum(1 for _ in open_neighbors(grid, (int(row), int(col))))
                if degree == 1:
                    dead += 1
                elif degree >= 3:
                    branch += 1

            score = self._score(path_length, branch, dead, total)
            return {
                "success": True,
                "error": None,
                "complexity_score": score,
                "path_length": path_length,
                "branch_point_count": branch,
                "dead_end_count": dead,
                "open_cell_count": total,
                "difficulty_level": self._difficulty(score),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
            }
        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": 0,
                "dead_end_count": 0,
                "open_cell_count": 0,
                "difficulty_level": "unknown",
                "start_point": None,
                "end_point": None,
            }

    @staticmethod
    def _score(path_length, branch, dead, total):
        if total == 0:
            return 0.0
        path_ratio = path_length / total
        branch_ratio = branch / total
        dead_ratio = dead / total
        raw = (
            COMPLEXITY_WEIGHTS["path"] * min(1.0, path_ratio * COMPLEXITY_RATIO_SCALES["path"])
            + COMPLEXITY_WEIGHTS["branch"] * min(1.0, branch_ratio * COMPLEXITY_RATIO_SCALES["branch"])
            + COMPLEXITY_WEIGHTS["dead_end"] * min(1.0, dead_ratio * COMPLEXITY_RATIO_SCALES["dead_end"])
        )
        return round(100.0 * raw, 2)

    @staticmethod
    def _difficulty(score):
        for upper, label in DIFFICULTY_LEVELS:
            if score < upper:
                return label
        return DIFFICULTY_LEVELS[-1][1]
