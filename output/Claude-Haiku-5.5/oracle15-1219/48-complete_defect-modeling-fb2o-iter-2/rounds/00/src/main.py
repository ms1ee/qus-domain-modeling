"""Command-line demonstration of the maze generation and solving system."""

import argparse
import sys
from typing import List, Optional

from config import Config
from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import PerformanceAnalyzer


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Maze generation and solving demo")
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="generate a maze, solve it and compare algorithms")
    demo.add_argument("--algorithm", default=None, choices=["dfs", "prim"])
    demo.add_argument("--size", type=int, default=None, help="cells per side")
    demo.add_argument("--seed", type=int, default=None)
    demo.add_argument("--iterations", type=int, default=None)
    demo.add_argument("--save", default=None, help="path of the .npy file to write")
    demo.add_argument("--config", default=None, help="optional JSON configuration file")

    load = sub.add_parser("load", help="load and validate a .npy maze")
    load.add_argument("path")
    return parser


def cmd_demo(args: argparse.Namespace) -> int:
    config = Config(args.config) if args.config else Config()
    algorithm = args.algorithm or config.get("default_generation_algorithm", "dfs")
    size = args.size if args.size is not None else config.get("default_maze_size", 15)
    iterations = args.iterations if args.iterations is not None else config.get(
        "default_iterations", 5)
    algorithms = config.get("comparison_algorithms", ["dfs", "bfs", "astar"])

    generated = MazeGenerator(seed=args.seed).generate(algorithm, size, [0, 0])
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return 1
    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print(f"Generated {algorithm} maze {maze.shape[0]}x{maze.shape[1]} "
          f"in {generated['generation_time']:.6f} s; start={start} end={end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: {'passed' if validation['valid'] else 'failed'}")
    for message in validation["errors"]:
        print(f"  - {message}")

    finder = PathFinder()
    for name in ("dfs", "bfs", "astar"):
        result = finder.solve(name, maze, start, end)
        print(f"{name:>5}: found={result['found_solution']} "
              f"length={result['path_length']} explored={result['explored_nodes_count']} "
              f"time={result['search_time']:.6f}s")

    analyzer = PerformanceAnalyzer(iterations=iterations)
    complexity = analyzer.evaluate_complexity(maze, start, end)
    print(f"Complexity: score={complexity.get('complexity_score')} "
          f"level={complexity.get('difficulty_level')} "
          f"branches={complexity.get('branch_point_count')} "
          f"dead_ends={complexity.get('dead_end_count')}")

    report = analyzer.compare_algorithms(maze, start, end, algorithms, iterations)
    if report["success"]:
        for line in report["recommendations"]:
            print(f"Recommendation: {line}")
    else:
        print(f"Comparison failed: {report['error']}")

    if args.save:
        saved = DataManager().save_maze(
            maze, args.save, metadata={"size": size, "algorithm": algorithm})
        print("Saved maze." if saved["success"] else f"Save failed: {saved['error']}")
        if not saved["success"]:
            return 1
    return 0


def cmd_load(args: argparse.Namespace) -> int:
    loaded = DataManager().load_maze(args.path)
    if not loaded["success"]:
        print(f"Load failed: {loaded['error']}")
        return 1
    print(f"Loaded maze shape={loaded['maze_matrix'].shape} metadata={loaded['metadata']}")
    validation = loaded["validation"]
    print(f"Validation: {'passed' if validation['valid'] else 'failed'}")
    for message in validation["errors"]:
        print(f"  - {message}")
    return 0 if validation["valid"] else 2


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "demo":
            return cmd_demo(args)
        if args.command == "load":
            return cmd_load(args)
    except Exception as exc:  # top-level guard so the CLI never crashes silently
        print(f"Error: {exc}")
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
