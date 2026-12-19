"""Command-line demo: generate, save/load, validate, solve, compare and score mazes."""

import argparse
import sys

from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer, format_comparison_report


def _print_maze(maze):
    for row in maze:
        print("".join("#" if cell else "." for cell in row))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Maze generation and solving demo")
    parser.add_argument("--algorithm", default="dfs", help="generator: dfs or prim")
    parser.add_argument("--size", type=int, default=10, help="cells per side")
    parser.add_argument("--start", type=int, nargs=2, default=[0, 0], metavar=("ROW", "COL"))
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--remove-walls", type=int, default=0, dest="remove_walls")
    parser.add_argument("--save", default=None, help="save path (.npy)")
    parser.add_argument("--load", default=None, help="load and validate an existing .npy maze")
    parser.add_argument("--iterations", type=int, default=3)
    args = parser.parse_args(argv)

    data_manager = DataManager()
    if args.load:
        loaded = data_manager.validate_maze_file(args.load)
        print(f"Loaded {args.load}: valid={loaded['valid']} ({loaded['message']})")
        if not loaded["valid"] or not loaded.get("loaded"):
            return 1
        maze = data_manager.load_maze(args.load)["maze_matrix"]
        start = end = None
    else:
        generated = MazeGenerator().generate(args.algorithm, args.size, args.start, args.seed)
        if not generated["success"]:
            print(f"Generation failed: {generated['error']}")
            return 1
        maze = generated["maze_matrix"]
        start, end = generated["start_point"], generated["end_point"]
        print(f"Generated {generated['algorithm']} maze in {generated['generation_time']:.6f} s; "
              f"start={start} end={end}")

        if args.remove_walls > 0:
            generator = MazeGenerator()
            try:
                maze = generator.remove_walls(maze, args.remove_walls, args.seed)
                print(f"Removed {generator.last_removed_count} wall(s)")
            except (TypeError, ValueError, RuntimeError) as exc:
                print(f"Wall removal failed: {exc}")
                return 1

        if args.save:
            saved = data_manager.save_maze(maze, args.save, {"algorithm": args.algorithm, "seed": args.seed})
            print("Saved to", saved["path"] if saved["success"] else f"failed: {saved['error']}")

    _print_maze(maze)
    print("Validation:", MazeValidator().validate(maze, start, end)["message"])

    if start is None or end is None:
        from utils.performance import PerformanceAnalyzer as _PA  # noqa: F401  (kept for clarity)
        open_idx = [[int(r), int(c)] for r, c in zip(*((maze == 0).nonzero()))]
        start, end = open_idx[0], open_idx[-1]

    finder = PathFinder()
    for name in ("dfs", "bfs", "astar"):
        outcome = finder.solve(name, maze, start, end)
        if outcome["error"]:
            print(f"{name}: error: {outcome['error']}")
        else:
            print(f"{name}: found={outcome['found_solution']} explored={outcome['explored_nodes_count']} "
                  f"path_length={outcome['path_length']} time={outcome['search_time']:.6f}s")

    analyzer = PerformanceAnalyzer()
    report = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], args.iterations)
    print(format_comparison_report(report))

    complexity = analyzer.evaluate_complexity(maze)
    if complexity["success"]:
        print(f"Complexity score: {complexity['complexity_score']} ({complexity['difficulty_level']})")
        print("Statistics:", complexity["statistics"])
    else:
        print("Complexity evaluation failed:", complexity["error"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
