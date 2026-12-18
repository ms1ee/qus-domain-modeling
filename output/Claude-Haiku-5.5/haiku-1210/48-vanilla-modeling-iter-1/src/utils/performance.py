"""Performance analysis: algorithm comparison and maze complexity evaluation."""

import numbers
import statistics

from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.grid import bfs_distances, neighbors, open_list


class PerformanceAnalyzer:
    """Compares search algorithms and evaluates maze complexity."""

    SPACE_COMPLEXITY = {
        "dfs": "O(V): explicit stack, visited matrix and parent map; typically the lowest memory use",
        "bfs": "O(V): FIFO queue can hold a full frontier, plus visited matrix and parent map",
        "astar": "O(V): open heap and g-score map, plus closed matrix; grows with frontier size",
    }

    DIFFICULTY_THRESHOLDS = ((15.0, "easy"), (40.0, "medium"), (100.0, "hard"))

    def __init__(self):
        self.iterations = 1
        self.space_complexity = ""

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None, iterations=3):
        """Run each algorithm several times and build a comparison report."""
        if algorithms is None:
            algorithms = list(PathFinder.ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return self._error("algorithms must be a non-empty list of algorithm names")
        if isinstance(iterations, bool) or not isinstance(iterations, numbers.Integral) or iterations < 1:
            return self._error("iterations must be a positive integer")

        self.iterations = int(iterations)
        names = []
        for algorithm in algorithms:
            name = str(algorithm).strip().lower()
            if name not in PathFinder.ALGORITHMS:
                return self._error(
                    f"unsupported algorithm {algorithm!r}; supported: {list(PathFinder.ALGORITHMS)}"
                )
            if name not in names:
                names.append(name)

        finder = PathFinder()
        time_stats, explored_stats, length_stats, found_stats = {}, {}, {}, {}
        for name in names:
            times, explored, lengths, founds = [], [], [], []
            for _ in range(self.iterations):
                outcome = finder.solve(name, maze_matrix, start_point, end_point)
                if outcome.get("error"):
                    return self._error(outcome["error"])
                times.append(outcome["search_time"])
                explored.append(outcome["explored_nodes_count"])
                lengths.append(outcome["path_length"])
                founds.append(outcome["found_solution"])
            time_stats[name] = {
                "mean": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "std": statistics.pstdev(times),
            }
            explored_stats[name] = {
                "mean": statistics.mean(explored),
                "min": min(explored),
                "max": max(explored),
            }
            length_stats[name] = lengths[-1]
            found_stats[name] = all(founds)

        recommendations = self._recommend(names, time_stats, explored_stats, length_stats, found_stats)
        report = self._format_report(names, time_stats, explored_stats, length_stats, found_stats)
        self.space_complexity = "; ".join(f"{n}: {self.SPACE_COMPLEXITY[n]}" for n in names)
        return {
            "error": None,
            "algorithms": names,
            "iterations": self.iterations,
            "time_statistics": time_stats,
            "nodes_explored": explored_stats,
            "path_lengths": length_stats,
            "found": found_stats,
            "space_complexity": {n: self.SPACE_COMPLEXITY[n] for n in names},
            "recommendations": recommendations,
            "report": report,
        }

    def evaluate_complexity(self, maze_matrix):
        """Compute complexity score, branch points, dead ends and difficulty level."""
        errors = MazeValidator().check_structure(maze_matrix)
        if errors:
            return self._complexity_error("; ".join(errors))
        open_grid = open_list(maze_matrix)
        open_cells = [
            (row, col)
            for row, values in enumerate(open_grid)
            for col, value in enumerate(values)
            if value
        ]
        if not open_cells:
            return self._complexity_error("maze has no open (0) cells")

        first = open_cells[0]
        from_first = bfs_distances(open_grid, first)
        far_one = max(from_first, key=lambda node: (from_first[node], node))
        from_far = bfs_distances(open_grid, far_one)
        path_length = max(from_far.values())

        branch_points = 0
        dead_ends = 0
        for row, col in open_cells:
            degree = len(neighbors(open_grid, row, col))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        score = round(0.5 * path_length + 0.3 * dead_ends + 0.2 * branch_points, 2)
        level = "expert"
        for threshold, label in self.DIFFICULTY_THRESHOLDS:
            if score < threshold:
                level = label
                break
        return {
            "error": None,
            "complexity_score": score,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "difficulty_level": level,
            "open_cells": len(open_cells),
            "size": list(maze_matrix.shape),
        }

    def _recommend(self, names, time_stats, explored_stats, length_stats, found_stats):
        found = [n for n in names if found_stats[n]]
        if not found:
            return ["No algorithm found a path; check that start and end points are open and connected."]
        recs = []
        shortest = min(length_stats[n] for n in found)

        if "bfs" in found:
            recs.append(
                f"BFS guarantees the shortest path (length {length_stats['bfs']}); "
                "use it when an optimal path is required in mazes with multiple routes."
            )
        if "astar" in found:
            if length_stats["astar"] == shortest:
                recs.append(
                    f"A* returned an optimal path (length {length_stats['astar']}); "
                    "it is suitable for complex mazes where guided search saves work."
                )
        if "astar" in found and "bfs" in found:
            bfs_explored = explored_stats["bfs"]["mean"]
            astar_explored = explored_stats["astar"]["mean"]
            if bfs_explored > 0:
                ratio = astar_explored / bfs_explored
                if ratio <= 0.8:
                    recs.append(
                        f"A* explored {ratio * 100:.1f}% of the nodes BFS explored "
                        f"({astar_explored:.0f} vs {bfs_explored:.0f}); recommended for large or complex mazes."
                    )
                else:
                    recs.append(
                        f"On this maze A* explored {ratio * 100:.1f}% of BFS's nodes; the heuristic "
                        "gives limited savings, so BFS is equally suitable for small mazes."
                    )
        if "dfs" in found:
            if length_stats["dfs"] > shortest:
                recs.append(
                    f"DFS path is {length_stats['dfs'] - shortest} steps longer than the shortest path; "
                    "use DFS when memory is limited or any solution is acceptable."
                )
            else:
                recs.append(
                    "DFS found a shortest path on this maze, but this is not guaranteed in general."
                )
        fastest = min(found, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"{fastest.upper()} had the lowest average search time "
            f"({time_stats[fastest]['mean'] * 1000:.3f} ms) on this maze."
        )
        return recs

    @staticmethod
    def _format_report(names, time_stats, explored_stats, length_stats, found_stats):
        lines = ["Algorithm performance comparison", "-" * 60]
        lines.append(f"{'algorithm':<10}{'mean time (ms)':>16}{'explored (mean)':>18}{'path length':>14}{'found':>8}")
        for name in names:
            lines.append(
                f"{name:<10}{time_stats[name]['mean'] * 1000:>16.3f}"
                f"{explored_stats[name]['mean']:>18.1f}{length_stats[name]:>14}"
                f"{str(found_stats[name]):>8}"
            )
        return "\n".join(lines)

    @staticmethod
    def _error(message):
        return {
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "nodes_explored": {},
            "path_lengths": {},
            "found": {},
            "space_complexity": {},
            "recommendations": [],
            "report": "",
        }

    @staticmethod
    def _complexity_error(message):
        return {
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "open_cells": 0,
            "size": None,
        }
