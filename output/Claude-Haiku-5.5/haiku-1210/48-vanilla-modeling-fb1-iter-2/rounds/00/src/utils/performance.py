"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import statistics
import tracemalloc

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import farthest_node, parse_point, passable_neighbors, prepare_maze
from path_finder import PathFinder

ALGORITHM_LABELS = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case (explicit stack, low overhead in single-path cases)",
    "bfs": "O(V) (FIFO queue, parent map and visited matrix)",
    "astar": "O(V) (priority queue, g-score map and visited matrix)",
}

COMPLEXITY_THRESHOLDS = (("easy", 20.0), ("medium", 50.0), ("hard", 100.0))


def _time_statistics(samples):
    """Summarise timing samples (seconds)."""
    return {
        "mean_s": sum(samples) / len(samples),
        "median_s": statistics.median(samples),
        "min_s": min(samples),
        "max_s": max(samples),
        "stdev_s": statistics.stdev(samples) if len(samples) > 1 else 0.0,
        "iterations": len(samples),
    }


def _recommendations(names, time_stats, explored, lengths, found, space):
    """Generate recommendations from measured performance data."""
    recs = []
    solved = [n for n in names if found[n]]
    if not solved:
        return [
            "No algorithm found a path between the start and end points; "
            "check that they belong to the same open region."
        ]

    fastest = min(solved, key=lambda n: time_stats[n]["mean_s"])
    recs.append(
        f"Fastest average search time: {ALGORITHM_LABELS[fastest]} "
        f"({time_stats[fastest]['mean_s'] * 1000:.3f} ms)."
    )

    shortest = min(lengths[n] for n in solved)
    optimal = [n for n in solved if lengths[n] == shortest]
    recs.append(
        f"Shortest path length found: {shortest} cells by "
        f"{', '.join(ALGORITHM_LABELS[n] for n in optimal)}. "
        "BFS and A* guarantee shortest paths; choose them when optimality matters."
    )

    longer = [n for n in solved if lengths[n] > shortest]
    if longer:
        recs.append(
            f"{', '.join(ALGORITHM_LABELS[n] for n in longer)} returned longer paths; "
            "DFS is suited to quickly finding any single path rather than the optimal one."
        )

    if "astar" in solved and "bfs" in solved:
        if explored["astar"] < explored["bfs"]:
            ratio = explored["astar"] / explored["bfs"]
            recs.append(
                f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS; "
                "A* is recommended for large or complex mazes."
            )
        else:
            recs.append(
                "A* did not reduce the explored node count on this maze; "
                "BFS is adequate for small or open mazes."
            )

    lowest_memory = min(solved, key=lambda n: space[n])
    recs.append(
        f"Lowest peak memory during search: {ALGORITHM_LABELS[lowest_memory]} "
        f"({space[lowest_memory]} bytes); DFS suits memory-constrained single-path searches."
    )
    return recs


class PerformanceAnalyzer:
    """Compares path-finding algorithms on a maze."""

    def __init__(self):
        self.iterations = 0
        self.algorithms = []
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm repeatedly and build a comparison report.

        Args:
            maze_matrix: 2D maze with 0 paths and 1 walls.
            start_point, end_point: [row, column] coordinates.
            algorithms: list of at least two of "dfs", "bfs", "astar".
            iterations: positive number of timing iterations.

        Returns:
            dict with success, error, time_statistics, explored_node_comparison,
            path_length_comparison, space_usage_bytes, space_complexity,
            found_solution and recommendations (list[str]).
        """

        def failure(message):
            return {
                "success": False,
                "error": message,
                "time_statistics": {},
                "explored_node_comparison": {},
                "path_length_comparison": {},
                "space_usage_bytes": {},
                "space_complexity": {},
                "found_solution": {},
                "recommendations": [],
            }

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            return failure("iterations must be a positive integer")
        if iterations < 1:
            return failure("iterations must be a positive integer")
        if not isinstance(algorithms, (list, tuple)):
            return failure("algorithms must be a list of algorithm names")

        names = []
        for algo in algorithms:
            key = algo.lower() if isinstance(algo, str) else ""
            if key not in ALGORITHM_LABELS:
                return failure(f"unsupported algorithm {algo!r}; choose from dfs, bfs, astar")
            if key not in names:
                names.append(key)
        if len(names) < 2:
            return failure("at least two distinct algorithms are required for comparison")

        try:
            maze = prepare_maze(maze_matrix)
            start = parse_point(start_point, "start_point", maze.shape)
            end = parse_point(end_point, "end_point", maze.shape)
        except ValueError as exc:
            return failure(str(exc))
        if maze[start] != 0 or maze[end] != 0:
            return failure("start_point and end_point must be open path cells")

        iterations = int(iterations)
        self.iterations = iterations
        self.algorithms = list(names)

        time_stats, explored, lengths, found, space = {}, {}, {}, {}, {}
        for name in names:
            samples = []
            last = None
            for _ in range(iterations):
                last = self.finder.solve(name, maze, start, end)
                if not last["success"]:
                    return failure(last["error"])
                samples.append(last["search_time"])

            was_tracing = tracemalloc.is_tracing()
            if not was_tracing:
                tracemalloc.start()
            before = tracemalloc.get_traced_memory()[0]
            tracemalloc.reset_peak()
            self.finder.solve(name, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
            space[name] = int(max(0, peak - before))
            if not was_tracing:
                tracemalloc.stop()

            time_stats[name] = _time_statistics(samples)
            explored[name] = last["explored_nodes_count"]
            lengths[name] = last["path_length"]
            found[name] = last["found_solution"]

        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": iterations,
            "start_point": list(start),
            "end_point": list(end),
            "found_solution": found,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "space_usage_bytes": space,
            "space_complexity": {n: SPACE_COMPLEXITY[n] for n in names},
            "recommendations": _recommendations(names, time_stats, explored, lengths, found, space),
        }

    @staticmethod
    def format_report(result):
        """Render a comparison result as a readable text report."""
        if not result.get("success"):
            return f"Comparison failed: {result.get('error')}"
        lines = ["Algorithm performance comparison", "=" * 34]
        header = f"{'Algorithm':<10}{'mean ms':>12}{'explored':>12}{'path len':>12}{'peak bytes':>14}"
        lines.append(header)
        for name in result["algorithms"]:
            t = result["time_statistics"][name]
            lines.append(
                f"{ALGORITHM_LABELS[name]:<10}{t['mean_s'] * 1000:>12.3f}"
                f"{result['explored_node_comparison'][name]:>12}"
                f"{result['path_length_comparison'][name]:>12}"
                f"{result['space_usage_bytes'][name]:>14}"
            )
        lines.append("")
        lines.append("Space complexity:")
        for name in result["algorithms"]:
            lines.append(f"  {ALGORITHM_LABELS[name]}: {result['space_complexity'][name]}")
        lines.append("")
        lines.append("Recommendations:")
        for rec in result["recommendations"]:
            lines.append(f"  - {rec}")
        return "\n".join(lines)


def _difficulty_level(score):
    for label, limit in COMPLEXITY_THRESHOLDS:
        if score < limit:
            return label
    return "expert"


class ComplexityEvaluator:
    """Evaluates maze complexity from path length, branch points and dead ends.

    complexity_score = 0.5 * path_length + 0.3 * branch_points + 0.2 * dead_ends
    where path_length is the number of cells on the shortest start-to-end path.
    """

    def __init__(self, maze_size=None):
        self.maze_size = maze_size

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Return a dict with success, error, complexity_score, path_length,
        branch_points, dead_ends, difficulty_level and maze_size.

        When start_point is omitted the first open cell (row-major) is used;
        when end_point is omitted the cell farthest from start is used.
        """
        failure = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "maze_size": None,
        }
        try:
            maze = prepare_maze(maze_matrix)
            open_cells = np.argwhere(maze == 0)
            if open_cells.size == 0:
                raise ValueError("maze contains no path cells")
            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = parse_point(start_point, "start_point", maze.shape)
            if end_point is None:
                end = farthest_node(maze, start)
            else:
                end = parse_point(end_point, "end_point", maze.shape)
            if maze[start] != 0 or maze[end] != 0:
                raise ValueError("start_point and end_point must be open path cells")
            path = BFSSolver().solve(maze, start, end)["path"]
            if not path:
                raise ValueError("end_point is not reachable from start_point")
        except ValueError as exc:
            failure["error"] = str(exc)
            return failure

        branch_points = 0
        dead_ends = 0
        for r, c in open_cells:
            degree = len(passable_neighbors(maze, (int(r), int(c))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        path_length = len(path)
        score = round(0.5 * path_length + 0.3 * branch_points + 0.2 * dead_ends, 2)
        self.maze_size = maze.shape
        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": _difficulty_level(score),
            "maze_size": [int(maze.shape[0]), int(maze.shape[1])],
        }
