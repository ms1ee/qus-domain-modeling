"""Command-line demonstration of the maze generation and solving system."""

import argparse
from typing import Iterable, Optional, Sequence

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def render(maze, path: Iterable = ()) -> str:
    """Return a text rendering: '#' wall, ' ' passage, '*' path."""
    marks = {tuple(p) for p in path}
    lines = []
    for r in range(maze.shape[0]):
        row = []
        for c in range(maze.shape[1]):
            if (r, c) in marks:
                row.append("*")
            elif maze[r, c]:
                row.append("#")
            else:
                row.append(" ")
        lines.append("".join(row))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate, solve and analyse mazes.")
    parser.add_argument("--algorithm", default="dfs", choices=["dfs", "prim"],
                        help="maze generation algorithm")
    parser.add_argument("--size", type=int, default=21, help="maze size (rows = cols)")
    parser.add_argument("--seed", type=int, default=None, help="random seed")
    parser.add_argument("--solver", default="astar", choices=["dfs", "bfs", "astar"],
                        help="pathfinding algorithm")
    parser.add_argument("--compare", action="store_true",
                        help="compare all pathfinding algorithms")
    parser.add_argument("--save", default=None, help="save the maze to a .npy file")
    args = parser.parse_args(argv)

    generated = MazeGenerator(seed=args.seed).generate(
        args.algorithm, args.size, start_point=(0, 0))
    if not generated["success"]:
        print(f"Error: {generated['error']}")
        return 1

    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    validation = MazeValidator().validate(maze, start, end)
    print(f"Generated {args.algorithm} maze {maze.shape[0]}x{maze.shape[1]} "
          f"in {generated['generation_time']:.6f} s")
    print(f"Start {start} -> End {end}; valid={validation['valid']}")

    result = PathFinder().solve(args.solver, maze, start, end)
    if "error" in result:
        print(f"Error: {result['error']}")
        return 1
    print(f"{args.solver}: found={result['found_solution']} "
          f"path_length={result['path_length']} "
          f"explored={result['explored_nodes_count']} "
          f"time={result['search_time']:.6f} s")
    print(render(maze, result["path"]))

    analyzer = PerformanceAnalyzer()
    complexity = analyzer.evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity: score={complexity['complexity_score']} "
              f"level={complexity['difficulty_level']} "
              f"branches={complexity['branch_point_count']} "
              f"dead_ends={complexity['dead_end_count']}")

    if args.compare:
        report = analyzer.compare_algorithms(maze, start, end)
        print(report["summary"] if report["success"] else f"Error: {report['error']}")

    if args.save:
        saved = DataManager().save_maze(maze, args.save, {"algorithm": args.algorithm})
        print(f"Saved: {saved['save_path']}" if saved["success"] else f"Error: {saved['error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
