"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.grid_utils import (
    check_in_bounds,
    coerce_maze,
    distances_from,
    farthest_point,
    is_integer,
    open_neighbors,
    parse_point,
)
from path_finder import SUPPORTED_ALGORITHMS, PathFinder


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on a maze.

    Attributes:
        iterations (int): number of timed runs per algorithm.
        space_complexity (dict): per-algorithm space complexity description.
    """

    SPACE_COMPLEXITY = {
        "dfs": "O(V) worst case: the stack holds the current path; visited map is O(V)",
        "bfs": "O(V): the queue can hold a full frontier plus a parent map",
        "astar": "O(V): open heap plus g-score and parent maps",
    }

    def __init__(self):
        self.iterations = 1
        self.space_complexity = dict(self.SPACE_COMPLEXITY)
        self.path_finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=SUPPORTED_ALGORITHMS,
        iterations=3,
    ):
        """Run each algorithm repeatedly and build a comparison report.

        Returns:
            dict with keys success, error, iterations, time_statistics,
            explored_node_comparison, path_length_comparison,
            space_complexity, recommendations, report_text.
        """
        report = {
            "success": False,
            "error": None,
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
            "report_text": "",
        }
        try:
            if not is_integer(iterations) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            names = [str(a).strip().lower() for a in algorithms]
            if not names:
                raise ValueError("at least one algorithm must be given")
            for name in names:
                if name not in SUPPORTED_ALGORITHMS:
                    raise ValueError(f"unsupported algorithm '{name}'")

            maze = coerce_maze(maze_matrix)
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
            check_in_bounds(start, maze.shape, "start_point")
            check_in_bounds(end, maze.shape, "end_point")

            raw = {}
            for name in names:
                times, explored, lengths, found = [], [], [], []
                for _ in range(int(iterations)):
                    res = self.path_finder.solve(name, maze, start, end)
                    if res["error"]:
                        raise ValueError(res["error"])
                    times.append(res["search_time"])
                    explored.append(res["explored_nodes_count"])
                    lengths.append(res["path_length"])
                    found.append(res["found_solution"])
                t_arr = np.asarray(times, dtype=float)
                raw[name] = {
                    "mean_time": float(t_arr.mean()),
                    "min_time": float(t_arr.min()),
                    "max_time": float(t_arr.max()),
                    "std_time": float(t_arr.std()),
                    "explored": float(np.mean(explored)),
                    "path_length": int(lengths[-1]),
                    "found": bool(all(found)),
                }

            report["time_statistics"] = {
                n: {k: raw[n][k] for k in ("mean_time", "min_time", "max_time", "std_time")}
                for n in raw
            }
            report["explored_node_comparison"] = {n: raw[n]["explored"] for n in raw}
            report["path_length_comparison"] = {n: raw[n]["path_length"] for n in raw}
            report["space_complexity"] = {n: self.space_complexity[n] for n in raw}
            report["recommendations"] = self._recommendations(raw)
            report["iterations"] = int(iterations)
            report["report_text"] = self._format_report(raw, report["recommendations"])
            report["success"] = True
            self.iterations = int(iterations)
        except ValueError as exc:
            report["error"] = str(exc)
        return report

    @staticmethod
    def _recommendations(raw):
        recs = []
        found = [n for n in raw if raw[n]["found"]]
        if not found:
            return ["No algorithm found a path; verify the maze connectivity with MazeValidator."]

        shortest = min(raw[n]["path_length"] for n in found)
        shortest_algos = [n for n in found if raw[n]["path_length"] == shortest]
        recs.append(
            f"Shortest path length: {shortest} cells (found by {', '.join(shortest_algos)})."
        )
        if "bfs" in found:
            recs.append(
                "BFS guarantees the shortest path; it is suited to multi-path mazes where optimality matters."
            )

        fastest = min(found, key=lambda n: raw[n]["mean_time"])
        recs.append(
            f"Fastest measured runtime: {fastest} ({raw[fastest]['mean_time']:.6f} s mean)."
        )
        fewest = min(found, key=lambda n: raw[n]["explored"])
        recs.append(
            f"{fewest} explored the fewest nodes ({raw[fewest]['explored']:.0f})."
        )

        if "bfs" in found and "astar" in found and raw["bfs"]["explored"] > 0:
            ratio = raw["astar"]["explored"] / raw["bfs"]["explored"]
            if raw["astar"]["path_length"] == raw["bfs"]["path_length"] and ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of BFS's nodes while finding an optimal path of the same length; "
                    "prefer A* for larger or complex mazes with a known target."
                )
            else:
                recs.append(
                    f"On this maze A* explored {ratio * 100:.1f}% of BFS's nodes; the heuristic gives limited benefit, "
                    "so A* is best reserved for small, simple mazes."
                )

        if "dfs" in found:
            if raw["dfs"]["path_length"] > shortest:
                recs.append(
                    f"DFS path is {raw['dfs']['path_length'] - shortest} cells longer than the shortest path; "
                    "DFS does not guarantee optimality, but it is memory-efficient and suits single-path problems."
                )
            else:
                recs.append(
                    "DFS found a shortest path on this maze, but it does not guarantee this in general; "
                    "it suits single-path problems with low memory usage."
                )
        return recs

    @staticmethod
    def _format_report(raw, recommendations):
        lines = ["Algorithm performance comparison", "=" * 34]
        lines.append(f"{'algorithm':<10}{'mean time (s)':>16}{'explored':>12}{'path length':>14}")
        for name, data in raw.items():
            lines.append(
                f"{name:<10}{data['mean_time']:>16.6f}{data['explored']:>12.1f}{data['path_length']:>14}"
            )
        lines.append("")
        lines.append("Recommendations:")
        lines.extend(f"- {rec}" for rec in recommendations)
        return "\n".join(lines)


class ComplexityEvaluator:
    """Evaluate the structural complexity of a maze.

    The complexity score is 100 * path_length / open_cells, where path_length
    is the shortest path length between the start and end points and
    open_cells is the number of path cells. Branch points (3 or more open
    neighbours) and dead ends (exactly one open neighbour) are reported but
    do not contribute to the score. Larger mazes have proportionally shorter
    routes, so smaller mazes score higher.

    Difficulty levels: score >= 20 "Easy", >= 12 "Medium", otherwise "Hard".
    """

    def evaluate(self, maze_matrix, start_point=None, end_point=None):
        """Return a dict with complexity_score, path_length, branch_points,
        dead_ends, difficulty_level, success and error."""
        result = {
            "success": False,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": "Unknown",
            "error": None,
        }
        try:
            maze = coerce_maze(maze_matrix)
            open_cells = np.argwhere(maze == 0)
            if len(open_cells) == 0:
                raise ValueError("maze has no path cells")
            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = parse_point(start_point, "start_point")
                check_in_bounds(start, maze.shape, "start_point")
                if maze[start] != 0:
                    raise ValueError("start point must be a path cell")
            if end_point is None:
                end = farthest_point(maze, start)
            else:
                end = parse_point(end_point, "end_point")
                check_in_bounds(end, maze.shape, "end_point")
                if maze[end] != 0:
                    raise ValueError("end point must be a path cell")

            dist = distances_from(maze, start)
            if dist[end] < 0:
                raise ValueError("end point is not reachable from start point")
            path_length = int(dist[end])

            branch_points = 0
            dead_ends = 0
            for row, col in open_cells:
                degree = sum(1 for _ in open_neighbors(maze, int(row), int(col)))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            score = round(100.0 * path_length / len(open_cells), 2)
            if score >= 20:
                difficulty = "Easy"
            elif score >= 12:
                difficulty = "Medium"
            else:
                difficulty = "Hard"

            result.update(
                success=True,
                complexity_score=float(score),
                path_length=path_length,
                branch_points=branch_points,
                dead_ends=dead_ends,
                difficulty_level=difficulty,
            )
        except ValueError as exc:
            result["error"] = str(exc)
        return result
