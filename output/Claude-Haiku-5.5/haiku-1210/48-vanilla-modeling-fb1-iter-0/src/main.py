"""Command-line demonstration of the maze generation and solving system."""

from __future__ import annotations

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from config import Config  # noqa: E402
from maze_generator import MazeGenerator  # noqa: E402
from maze_validator import MazeValidator  # noqa: E402
from path_finder import PathFinder  # noqa: E402
from utils.data_manager import DataManager  # noqa: E402
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Maze generation and solving demo")
    parser.add_argument("--algorithm", default=None, choices=["dfs", "prim"],
                        help="generation algorithm")
    parser.add_argument("--size", type=int, default=None, help="cells per side")
    parser.add_argument("--seed", type=int, default=None, help="random seed")
    parser.add_argument("--config", default=None, help="optional JSON configuration file")
    parser.add_argument("--save", default=None, help="optional .npy path to save the maze")
    args = parser.parse_args(argv)

    config = Config(args.config) if args.config else Config()
    algorithm = args.algorithm or config.get("default_algorithm", "dfs")
    size = args.size if args.size is not None else config.get("default_size", 10)
    seed = args.seed if args.seed is not None else config.get("random_seed")

    generated = MazeGenerator().generate(algorithm, size, seed=seed)
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return 1
    maze = generated["maze_matrix"]
    start, end = generated["start_point"], generated["end_point"]
    print(f"Generated {algorithm} maze {maze.shape} in {generated['generation_time']:.6f} s")
    print(f"Start: {start}  End: {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} {validation['error_messages']}")

    finder = PathFinder()
    for name in ("dfs", "bfs", "astar"):
        res = finder.solve(name, maze, start, end)
        print(f"{name:>6}: found={res['found_solution']} steps={res['path_length']} "
              f"explored={res['explored_nodes_count']} time={res['search_time']:.6f}s")

    complexity = ComplexityEvaluator().evaluate(maze)
    if complexity["success"]:
        print(f"Complexity: score={complexity['complexity_score']} "
              f"level={complexity['difficulty_level']} branches={complexity['branch_points']} "
              f"dead_ends={complexity['dead_ends']}")

    report = PerformanceAnalyzer(iterations=config.get("default_iterations", 3)).compare_algorithms(
        maze, start, end, config.get("compare_algorithms", ["dfs", "bfs", "astar"]))
    if report["success"]:
        print(report["report"])

    if args.save:
        saved = DataManager(config.get("base_directory", ".")).save_maze(
            maze, args.save, {"algorithm": algorithm, "seed": seed})
        print(f"Save: {saved['success']} {saved['file_path'] or saved['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
